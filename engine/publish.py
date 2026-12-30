# Fila de publicação no YouTube: cada vídeo pronto entra uma vez, é enviado e fica agendado.
import argparse
import json
import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from engine import publish_send, youtube, youtube_text
from engine.locks import file_lock

ROOT = youtube.ROOT
QUEUE = ROOT / "output" / "youtube" / "fila.json"
HOURS = {False: ("YOUTUBE_LONG_HOURS", "10:00"), True: ("YOUTUBE_SHORT_HOURS", "12:00,16:00,20:00")}
MARGIN = timedelta(hours=1)  # folga para o YouTube processar antes da hora marcada


class Busy(RuntimeError):
    """Outro programa (ou o servidor) já está enviando."""

    def __init__(self) -> None:
        super().__init__("já há um envio em andamento; ele envia o que estiver na fila")


def queue_lock() -> AbstractContextManager[bool]:  # curta: cada leitura e gravação da fila
    return file_lock(QUEUE.with_name("fila.lock"))


def send_lock(timeout: float) -> AbstractContextManager[bool]:  # longa: o envio inteiro
    return file_lock(QUEUE.with_name("envio.lock"), timeout)


def load() -> list[dict]:
    """Arquivo quebrado gera erro de propósito: recomeçar do zero publicaria tudo de novo."""
    return json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []


def save(items: list[dict]) -> None:
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    tmp = QUEUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, QUEUE)


def update(item: dict) -> None:
    """Regrava só este item: o que entrou na fila durante o envio continua lá."""
    with queue_lock():
        items = load()
        keys = [old["key"] for old in items]
        if item["key"] in keys:
            items[keys.index(item["key"])] = item
        else:
            items.append(item)
        save(items)


def add(song: str, videos: list[Path], short: bool, lyrics: str, thumbnail: Path | None) -> str | None:
    """Registra os vídeos prontos. Música (e formato) já enviada não entra de novo: devolve o aviso.
    O que ainda não saiu do PC é trocado pela versão nova, sem somar duas versões na fila."""
    with queue_lock():
        with send_lock(0) as idle:  # "sending" de um programa que caiu não vale
            sending = not idle
        items = load()
        same = [item for item in items if item["song"] == song and item["short"] == short and "mix" not in item]
        # com sessão o envio já começou; se o arquivo dele sumiu, não há como retomar e a versão nova pode entrar
        if any(item.get("video_id") or (item.get("session") and Path(item["video"]).is_file())
               or (sending and item.get("sending")) for item in same):
            shape = "os Shorts" if short else "o vídeo completo"
            return (f"aviso: {song} já foi enviada ao YouTube; {shape} novo(s) ficou(aram) só no PC, "
                    "fora da fila de publicação")
        items = [item for item in items if item not in same]
        for number, video in enumerate(videos):
            items.append({"key": f"{song}/{video.name}", "song": song, "video": str(video), "short": short,
                          "number": number, "lyrics": lyrics,
                          "thumbnail": str(thumbnail) if thumbnail and not short else None})
        save(items)
        return None


def add_mix(video: Path, titles: list[str], starts: list[int]) -> None:
    """Registra um mix: vídeo longo, com um capítulo por música."""
    with queue_lock():
        items = load()
        items.append({"key": f"mix/{video.name}", "song": "Mix", "video": str(video), "short": False,
                      "number": sum("mix" in item for item in items), "lyrics": "", "thumbnail": None,
                      "mix": {"titles": titles, "starts": starts}})
        save(items)


def next_slot(short: bool, taken: set[str], now: datetime) -> str:
    """Próximo horário livre (hora do computador), em UTC, no formato que o YouTube aceita."""
    name, default = HOURS[short]
    hours = sorted(tuple(map(int, hour.split(":"))) for hour in (os.environ.get(name, "").strip() or default).split(","))
    for days in range(3650):
        day = (now + timedelta(days=days)).date()
        for hour, minute in hours:
            slot = datetime(day.year, day.month, day.day, hour, minute).astimezone()
            text = slot.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if slot >= now + MARGIN and text not in taken:
                return text
    raise RuntimeError(f"sem horário livre: confira {name} no .env")


def _expired(slot: str) -> bool:
    return datetime.fromisoformat(slot.replace("Z", "+00:00")) < datetime.now().astimezone() + MARGIN


def _slot(item: dict, items: list[dict]) -> str:
    taken = {other["publish_at"] for other in items if other["short"] == item["short"] and other.get("publish_at")}
    return next_slot(item["short"], taken, datetime.now().astimezone())


def _ordered(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda item: item["short"])  # o vídeo completo antes dos cortes


def _preview() -> int:
    with queue_lock():
        items = load()
    waiting = [item for item in _ordered(items) if not item.get("video_id") and publish_send.pending(item, True)]
    for item in waiting:
        if not item.get("session") or _expired(item["publish_at"]):
            item.pop("publish_at", None)
            item["publish_at"] = _slot(item, items)
        title = youtube_text.body_for(item, item["publish_at"])["snippet"]["title"]
        print(f"- {publish_send.local_time(item['publish_at'])}: {title}")
    return len(waiting)


def publish_pending(dry_run: bool = False, retry_rejected: bool = False,
                    on_rejected: Callable[[dict, Exception], None] | None = None) -> int:
    """Envia o que falta. Erro da conta ou da rede para tudo; vídeo recusado é anotado e os outros seguem."""
    if dry_run:
        return _preview()
    with send_lock(1) as free:
        if not free:
            raise Busy()
        sent, tried = 0, set()
        while True:  # relê a fila a cada item: pega o que entrou durante o envio
            with queue_lock():
                items = load()
                item = next((item for item in _ordered(items) if item["key"] not in tried
                             and publish_send.pending(item, retry_rejected)), None)
                if item is None:
                    return sent
                item["sending"] = True
                save(items)
            tried.add(item["key"])
            try:
                if not item.get("video_id"):
                    sent += publish_send.send_video(item, lambda one: _slot(one, items), _expired,
                                                    lambda: update(item))
                    update(item)
                publish_send.send_thumbnail(item)
            except youtube.YouTubeError as error:
                if not error.rejects_video():
                    raise
                item["rejected"] = str(error)
                for key in ("session", "publish_at", "size"):  # nada foi publicado: uma versão corrigida pode entrar
                    item.pop(key, None)
                print(f"O YouTube recusou {item['key']}: {error}")
                if on_rejected:
                    on_rejected(item, error)
            finally:
                item.pop("sending", None)
                update(item)


def auto_enabled() -> bool:
    return os.environ.get("YOUTUBE_AUTO", "").strip().lower() in ("1", "true", "sim", "yes")


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Envia ao YouTube os vídeos prontos, já agendados.")
    parser.add_argument("--login", action="store_true", help="autoriza o canal (uma vez)")
    parser.add_argument("--simular", action="store_true", help="só mostra o que seria enviado")
    args = parser.parse_args(argv)
    try:
        if args.login:
            youtube.login()
            print("Canal autorizado.")
        elif not publish_pending(args.simular, retry_rejected=True):
            print("Nenhum vídeo novo para enviar.")
    except Busy as busy:
        print(busy)
    except Exception as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
