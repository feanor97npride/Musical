# Fila de jobs em memória: um por vez, cada um roda a pipeline num subprocess e lê o progresso do stdout.
import json
import logging
import queue
import re
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from engine.cuts import plan_cuts
from engine.names import clean_name, make_slug, variant_name
from engine.pipeline import OUTPUT, ROOT
from web.runner import hide_paths, run_pipeline

UPLOADS = ROOT / "output" / "web"
STAGE_LINE = re.compile(r"^\[(\d+)/(\d+)\] (.+?)\.\.\.")
ERROR_LINE = re.compile(r"^erro: (.+)")
FRAME_LINE = re.compile(r"Rendered (\d+)/(\d+)")
logger = logging.getLogger(__name__)
MAX_AGE = 24 * 60 * 60  # segundos; shortcut: 24 h guardado no PC, subir se alguém precisar baixar depois
MAX_PENDING = 5  # shortcut: 5 envios esperando; subir se a fila recusar sem motivo


class QueueFull(Exception):
    """Fila cheia: a rota responde 429 e o usuário espera um envio terminar."""


@dataclass
class Job:
    id: str
    folder: Path
    audio: Path  # o nome do arquivo vira o nome da pasta de saída, por isso leva o nome da música
    style: str
    background: str
    clip: tuple[float, float] | None
    video: Path | None = None
    status: str = "queued"
    stage: str = "Na fila"
    message: str = ""
    cuts: int | None = None  # segundos por corte; None = um vídeo só
    ready_videos: list[Path] = field(default_factory=list)  # guardados quando o job termina
    step: int = 0  # etapa atual e total, lidos de "[3/7] ..." na saída da pipeline
    total: int = 0
    progress: float = 0.0  # de 0 a 1; nunca diminui (os cortes renderizam um depois do outro)
    background_image: Path | None = None  # imagem enviada pelo usuário; só vale com fundo "image"
    background_image_tiktok: Path | None = None  # imagem 9:16 do Full (duas imagens)
    format: str = "vertical"  # "horizontal" = 16:9 para o YouTube
    draft: dict | None = None  # textos para postar da letra (título, legenda, hashtags...); None = sem eles
    library_name: str | None = None  # pasta da música no Drive; None = envio pelo formulário (não vai para o Drive)
    kind: str = "video"  # "letra" = só transcreve a letra pelo áudio, sem vídeo
    finished: float = 0.0  # quando terminou (time.time); a limpeza apaga jobs antigos
    process: object | None = None  # subprocess em andamento: o cancelamento mata este processo
    cancelled: bool = False  # pedido de cancelamento: a pipeline não começa, ou é morta

    @property
    def lyrics(self) -> Path:
        return self.folder / "lyrics.txt"

    @property
    def transcript(self) -> Path:
        return self.folder / "letra.txt"  # letra gerada pelo áudio (job kind "letra")

    @property
    def videos(self) -> list[Path]:
        """Arquivos prontos do job: um por corte, ou o vídeo único."""
        if not self.cuts:
            return [self.video]
        song = json.loads((self.video.parent / "song.json").read_text(encoding="utf-8"))
        return [self.video.parent / f"video-{variant_name(self.style, self.background, clip, self.format)}.mp4"
                for clip in plan_cuts(song, self.cuts)]

    def read_line(self, line: str) -> None:
        stage = STAGE_LINE.match(line)
        if stage:
            self.step, self.total, self.stage, self.message = int(stage.group(1)), int(stage.group(2)), stage.group(3), ""
            self._advance(self.step - 1)
        error = ERROR_LINE.match(line)
        if error:
            self.message = hide_paths(error.group(1))
        frame = FRAME_LINE.search(line)
        if frame:
            self.message = f"quadro {frame.group(1)} de {frame.group(2)}"
            if int(frame.group(2)):
                self._advance(self.step - 1 + int(frame.group(1)) / int(frame.group(2)))

    def _advance(self, steps_done: float) -> None:
        if self.total:
            self.progress = max(self.progress, min(steps_done / self.total, 1.0))

    def to_dict(self) -> dict:
        data = {"status": self.status, "stage": self.stage, "message": self.message, "kind": self.kind,
                "step": self.step, "total": self.total, "progress": round(self.progress, 3)}
        if self.status == "done":
            data["videos"] = [path.name for path in self.ready_videos]
        return data


class JobQueue:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._pending: queue.Queue[Job] = queue.Queue()
        self._worker: threading.Thread | None = None
        self.on_ready: Callable[[Job], None] | None = None  # gancho: chamado quando um job termina bem (entrega no Drive)

    def create(self, filename: str, audio: bytes, lyrics: str, style: str, background: str,
               clip: tuple[float, float] | None, cuts: int | None = None,
               image: tuple[bytes, str] | None = None, fmt: str = "vertical", draft: dict | None = None,
               library_name: str | None = None, kind: str = "video") -> Job:
        self._admit()
        job_id = uuid.uuid4().hex
        folder = UPLOADS / job_id
        folder.mkdir(parents=True)
        job = Job(job_id, folder, folder / f"{clean_name(Path(filename).stem)}.mp3", style, background, clip,
                  cuts=cuts, format=fmt, draft=draft, library_name=library_name, kind=kind)
        job.audio.write_bytes(audio)
        if image:  # a imagem fica na pasta do job, com a extensão que o usuário enviou
            job.background_image = folder / f"fundo{image[1]}"
            job.background_image.write_bytes(image[0])
        job.lyrics.write_text(lyrics, encoding="utf-8", newline="")  # no Windows, sem isso cada \n vira \r\n
        # lê o arquivo de volta: o navegador manda \r\n e o pipeline normaliza, o nome da pasta tem que bater
        slug = make_slug(job.audio, job.lyrics.read_text(encoding="utf-8"))
        job.video = OUTPUT / slug / f"video-{variant_name(style, background, clip, fmt)}.mp4"
        self.jobs[job_id] = job
        self._pending.put(job)
        return job

    def clone(self, job: Job, fmt: str, cuts: int | None) -> Job:
        """Outro formato da mesma música (preset full): copia MP3, letra e textos; o cache da pipeline é reaproveitado."""
        source = job.background_image_tiktok if fmt == "vertical" and job.background_image_tiktok else job.background_image
        image = (source.read_bytes(), source.suffix) if source else None  # Full: 9:16 usa a imagem do TikTok
        return self.create(job.audio.name, job.audio.read_bytes(), job.lyrics.read_text(encoding="utf-8"),
                           job.style, job.background, None, cuts, image, fmt, job.draft)

    def create_letra(self, filename: str, audio: bytes) -> Job:
        """Job só de transcrição: guarda o MP3 e gera a letra; não há vídeo nem opções de render."""
        return self.create(filename, audio, "", "karaoke", "gradient", None, kind="letra")

    def _admit(self) -> None:
        """Apaga da memória e do disco os jobs terminados há mais de MAX_AGE; recusa envio com a fila cheia."""
        limite = time.time() - MAX_AGE
        for job_id, job in list(self.jobs.items()):
            if job.finished and job.finished < limite:
                del self.jobs[job_id]
                shutil.rmtree(job.folder, ignore_errors=True)  # a saída em output/ fica: é o cache das próximas gerações
        if self._pending.qsize() >= MAX_PENDING:
            raise QueueFull("muitos envios na fila: espere um terminar e tente de novo")

    def start(self) -> None:
        for folder in UPLOADS.glob("*"):  # reinício: a memória começou vazia, então pasta antiga não tem dono
            if folder.is_dir() and time.time() - folder.stat().st_mtime > MAX_AGE:
                shutil.rmtree(folder, ignore_errors=True)
        if self._worker is None:  # uma thread só: um job de cada vez
            self._worker = threading.Thread(target=self._work, daemon=True)
            self._worker.start()

    def _work(self) -> None:
        while True:
            job = self._pending.get()
            try:
                self._execute(job)
            except Exception:  # um erro fora da pipeline não pode parar a fila inteira
                logger.exception("erro inesperado no job %s", job.id)
                job.status, job.message, job.finished = "error", "erro inesperado no servidor; veja a janela do iniciador", time.time()

    def _deliver(self, job: Job) -> None:
        try:
            self.on_ready(job)
        except Exception:  # a cópia para o Drive não pode derrubar um job que já está pronto no PC
            logger.exception("não consegui copiar o job %s para a pasta do Drive", job.id)
            job.message = "aviso: não consegui copiar para a pasta do Drive; confira a sincronização no PC"

    def _execute(self, job: Job) -> None:
        job.status = "running"
        try:
            code = run_pipeline(job)
            if job.kind == "letra":
                ready = code == 0 and job.transcript.exists()
            else:
                ready = code == 0 and all(path.exists() for path in job.videos)  # lê o song.json dos cortes
                if ready:
                    job.ready_videos = job.videos  # guarda a lista: depois o song.json pode não estar mais lá
        except Exception:  # a pipeline nem chegou a rodar, ou o song.json não está lá
            logger.exception("erro inesperado no job %s", job.id)  # o detalhe com caminhos fica no terminal
            code, ready, job.message = 1, False, "erro inesperado no servidor; veja a janela do iniciador"
        if ready:
            job.status, job.stage, job.message, job.progress = "done", "Concluído", "", 1.0
            if self.on_ready:  # depois do status: um aviso da cópia para o Drive fica na mensagem do job pronto
                self._deliver(job)
        else:
            job.message = job.message or f"a pipeline terminou com código {code}"  # antes do status: o polling para em error
            job.status = "error"
        job.finished = time.time()
