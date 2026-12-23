# Fila de publicação no YouTube: cada vídeo pronto entra uma vez, é enviado e fica agendado.
import argparse
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from engine import youtube, youtube_text

ROOT = youtube.ROOT
QUEUE = ROOT / "output" / "youtube" / "fila.json"
HOURS = {False: ("YOUTUBE_LONG_HOURS", "10:00"), True: ("YOUTUBE_SHORT_HOURS", "12:00,16:00,20:00")}
MARGIN = timedelta(hours=1)  # folga para o YouTube processar antes da hora marcada
LOCK = threading.Lock()


def load() -> list[dict]:
    """Arquivo quebrado gera erro de propósito: recomeçar do zero publicaria tudo de novo."""
    return json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []


def save(items: list[dict]) -> None:
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    tmp = QUEUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, QUEUE)


def add(song: str, videos: list[Path], short: bool, lyrics: str, thumbnail: Path | None) -> str | None:
    """Registra os vídeos prontos. Música (e formato) já enviada não entra de novo: devolve o aviso.
    O que ainda não saiu do PC é trocado pela versão nova, sem somar duas versões na fila."""
    with LOCK:
        items = load()
        same = [item for item in items if item["song"] == song and item["short"] == short]
        # com sessão o envio já começou; se o arquivo dele sumiu, não há como retomar e a versão nova pode entrar
        if any(item.get("video_id") or (item.get("session") and Path(item["video"]).is_file()) for item in same):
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


def publish_pending(dry_run: bool = False) -> int:
    """Envia o que falta, parando na primeira falha. Devolve quantos vídeos enviou (ou enviaria)."""
    with LOCK:
        items, sent = load(), 0
        now = datetime.now().astimezone()
        taken = {(item["short"], item["publish_at"]) for item in items if item.get("publish_at")}
        for item in sorted(items, key=lambda item: item["short"]):  # o vídeo completo antes dos cortes
            if item.get("video_id") or not Path(item["video"]).is_file():
                continue
            size = Path(item["video"]).stat().st_size
            if item.get("session") and item.get("size", size) != size:  # arquivo refeito: a sessão antiga não serve
                item.pop("session")
            slot = item.get("publish_at") if item.get("session") else None
            slot = slot or next_slot(item["short"], {when for short, when in taken if short == item["short"]}, now)
            taken.add((item["short"], slot))
            body = youtube_text.body(item["song"], item["short"], item["number"], item["lyrics"], slot)
            local = datetime.fromisoformat(slot.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
            sent += 1
            if dry_run:
                print(f"- {local}: {body['snippet']['title']}")
                continue

            def remember(session: str, item: dict = item, slot: str = slot, size: int = size) -> None:
                item.update(session=session, publish_at=slot, size=size)
                save(items)

            item["video_id"] = youtube.upload(Path(item["video"]), body, item.get("session"), remember)
            item["publish_at"] = slot
            save(items)
            print(f"Enviado, fica público em {local}: {body['snippet']['title']}")
            image = item.get("thumbnail")
            if image and Path(image).is_file():
                try:
                    youtube.set_thumbnail(item["video_id"], Path(image))
                except RuntimeError as error:  # canal sem telefone verificado: o vídeo já está lá
                    print(f"Aviso: a miniatura não foi aceita ({error})")
        return sent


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
        elif not publish_pending(args.simular):
            print("Nenhum vídeo novo para enviar.")
    except Exception as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
