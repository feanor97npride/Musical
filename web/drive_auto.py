# Drive automático: uma thread olha a pasta de entrada e gera sozinha as músicas que aparecem ou mudam.
import json
import logging
import os
import time
from pathlib import Path

from engine.pipeline import OUTPUT
from web import limites, telegram
from web.drive_scan import current, file_part, signature, vertical_image  # noqa: F401
from web.jobs import MAX_PENDING, JobQueue, QueueFull
from web.library import load_song, lone_mp3, song_files

logger = logging.getLogger(__name__)
STATE = OUTPUT / "drive-auto.json"  # fora do Git: nome da pasta -> assinatura dos arquivos já processados
# espelha web/static/presets.js: (formato, segundos por corte; None = vídeo inteiro)
PRESETS = {"full": [("horizontal", None), ("vertical", 90)], "tiktok": [("vertical", 90)], "yt": [("horizontal", None)]}
DEFAULT_INTERVAL = 60  # segundos entre uma varredura e outra
MIN_INTERVAL = 5


def enabled() -> bool:
    return os.environ.get("DRIVE_AUTO", "").strip().lower() in ("1", "true", "sim", "yes")


def load_state() -> dict[str, str] | None:
    """None quando o arquivo não existe ou está quebrado: a primeira varredura só registra o que já está na pasta."""
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_state(state: dict[str, str]) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def create_jobs(queue: JobQueue, root: Path, name: str, preset: str) -> list:
    """Um job por formato do atalho (devolve os jobs). ValueError = música que não dá para gerar (grande demais, letra vazia)."""
    song = load_song(root, name)
    if song is None:
        raise ValueError("a pasta precisa de exatamente um MP3 e um TXT")
    audio, lyrics, image = song
    if not lyrics.strip():
        raise ValueError("a letra da pasta está vazia")
    background = "image" if image else "gradient"
    tall = vertical_image(root / name)
    if tall and tall.stat().st_size > limites.MAX_IMAGE_BYTES:
        raise ValueError("a imagem 9:16 passa do limite de tamanho")
    tall_image = (tall.read_bytes(), tall.suffix.lower()) if tall else None
    jobs = []
    for video_format, cuts in PRESETS[preset]:
        picture = tall_image if video_format == "vertical" and tall_image else image
        job = queue.create(f"{name}.mp3", audio, lyrics, "karaoke", background, None, cuts, picture, video_format, library_name=name)
        jobs.append(job)
    return jobs


def finish_generations(state: dict[str, str], generating: dict) -> None:
    """A pasta só é marcada como feita quando todos os jobs dela terminam. Se o PC reiniciar antes, ela volta à fila."""
    for name, (jobs, sig) in list(generating.items()):
        if all(job.status in ("done", "error") for job in jobs):  # erro e cancelado também contam: não repete sozinho
            del generating[name]
            state[name] = sig
            save_state(state)


def start_transcription(queue: JobQueue, root: Path, name: str, sig: str, transcribing: dict) -> None:
    """Pasta só com MP3: cria o job que transcreve a letra pelo áudio. ValueError = MP3 grande demais."""
    mp3 = lone_mp3(root / name)
    if mp3 is None:
        raise ValueError("a pasta mudou: não tem mais só um MP3")
    if mp3.stat().st_size > limites.MAX_BYTES:
        raise ValueError(f"o MP3 passa do limite de {limites.MAX_BYTES // (1024 * 1024)} MB")
    transcribing[name] = (queue.create_letra(f"{name}.mp3", mp3.read_bytes()), sig)


def finish_transcriptions(root: Path, state: dict[str, str], transcribing: dict) -> None:
    """Job de transcrição pronto: grava o letra.txt na pasta, que passa a ser uma música normal. Com erro: avisa e não repete."""
    for name, (job, sig) in list(transcribing.items()):
        if job.status not in ("done", "error"):
            continue
        del transcribing[name]
        try:
            text = job.transcript.read_text(encoding="utf-8") if job.status == "done" else ""
            if text.strip():
                mp3 = lone_mp3(root / name)  # um TXT pode ter chegado durante a transcrição, ou o MP3 mudou
                if mp3 is None or sig.split("|")[0] != file_part(mp3):
                    logger.info("Drive automático: a pasta %s mudou; a letra transcrita foi descartada", name)
                    continue
                with (root / name / "letra.txt").open("x", encoding="utf-8", newline="") as file:  # "x": nunca sobrescreve
                    file.write(text)  # newline="": sem \r\n extra no Windows
                logger.info("Drive automático: letra de %s gravada em letra.txt", name)
                continue
        except OSError:
            logger.warning("Drive automático não conseguiu gravar o letra.txt de %s", name)
        reason = job.message or "nenhuma fala reconhecida"
        logger.warning("Drive automático não transcreveu %s: %s", name, reason)
        telegram.send(f"Não consegui transcrever a letra de {name}: {reason}")
        state[name] = sig  # não repete até a pasta mudar
        save_state(state)


def scan_once(queue: JobQueue, root: Path, state: dict[str, str], waiting: dict[str, str], preset: str,
              transcribing: dict | None = None, generating: dict | None = None) -> None:
    """Gera as músicas novas ou alteradas que ficaram iguais em duas varreduras seguidas (sem TXT, transcreve antes)."""
    transcribing = {} if transcribing is None else transcribing
    generating = {} if generating is None else generating
    finish_generations(state, generating)
    finish_transcriptions(root, state, transcribing)
    for name, sig in current(root).items():
        if state.get(name) == sig or name in transcribing or name in generating:
            continue
        if waiting.get(name) != sig:  # primeira vez que vê esta versão: espera a próxima varredura
            waiting[name] = sig
            continue
        queued = sum(job.status == "queued" for job in queue.jobs.values())
        only_mp3 = song_files(root / name) is None  # sem TXT: o primeiro job é a transcrição
        if queued + (1 if only_mp3 else len(PRESETS[preset])) > MAX_PENDING:  # sem lugar para todos os jobs: tenta no próximo ciclo
            logger.info("fila cheia: %s fica para a próxima varredura", name)
            return
        try:
            if only_mp3:
                start_transcription(queue, root, name, sig, transcribing)
                waiting.pop(name, None)
                logger.info("Drive automático: %s sem TXT, transcrevendo a letra", name)
                continue  # o estado só é salvo quando a transcrição termina
            generating[name] = (create_jobs(queue, root, name, preset), sig)
            waiting.pop(name, None)
            logger.info("Drive automático: %s na fila (%s)", name, preset)
            continue  # o estado só é salvo quando os jobs terminam
        except QueueFull:
            return
        except ValueError as error:  # não adianta tentar de novo até a pasta mudar
            logger.warning("Drive automático ignorou %s: %s", name, error)
        except OSError:  # o Drive pode estar apagando ou movendo o arquivo agora
            logger.warning("Drive automático não conseguiu ler %s; tenta de novo", name)
            continue
        state[name] = sig
        waiting.pop(name, None)
        save_state(state)


def watch(queue: JobQueue) -> None:
    root = Path(os.environ.get("DRIVE_INPUT_DIR", "").strip())
    preset = os.environ.get("DRIVE_AUTO_PRESET", "full").strip().lower()
    if preset not in PRESETS:
        logger.error("DRIVE_AUTO_PRESET inválido (%s): use full, tiktok ou yt", preset)
        return
    try:
        interval = max(MIN_INTERVAL, int(os.environ.get("DRIVE_AUTO_INTERVAL", DEFAULT_INTERVAL)))
    except ValueError:
        interval = DEFAULT_INTERVAL
    state: dict[str, str] | None = load_state()
    waiting: dict[str, str] = {}
    transcribing: dict = {}  # pasta -> (job de transcrição, assinatura do MP3 sem letra)
    generating: dict = {}  # pasta -> (jobs de vídeo, assinatura): ainda não terminaram
    while True:
        try:
            if root.is_dir():  # Drive desligado: espera ele voltar
                if state is None:  # primeira ativação: só registra o que já existe, sem gerar tudo de uma vez
                    state = current(root)
                    save_state(state)
                    logger.info("Drive automático ligado: %d música(s) já na pasta; só as novas serão geradas", len(state))
                scan_once(queue, root, state, waiting, preset, transcribing, generating)
        except Exception:  # nada pode matar a thread
            logger.exception("erro na varredura do Drive automático")
        time.sleep(interval)
