# Envio de um item da fila: horário, vídeo e miniatura. Quem grava a fila é o engine/publish.py.
import shutil
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx

from engine import youtube, youtube_text

AUTH_OR_LIMIT = ("invalid_grant", "quotaExceeded", "rateLimit")


def local_time(slot: str) -> str:
    return datetime.fromisoformat(slot.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")


def pending(item: dict, retry_rejected: bool) -> bool:
    """Falta enviar o vídeo, ou a miniatura de um vídeo que já subiu."""
    if item.get("video_id"):
        return item.get("thumbnail_done") is False and Path(item.get("thumbnail") or "-").is_file()
    return Path(item["video"]).is_file() and (retry_rejected or not item.get("rejected"))


def send_video(item: dict, slot_for: Callable[[dict], str], expired: Callable[[str], bool],
               save: Callable[[], None]) -> bool:
    """Envia o vídeo do item. Devolve False se o envio anterior já tinha terminado."""
    video = Path(item["video"])
    size = video.stat().st_size
    if item.get("session") and item.get("size", size) != size:  # arquivo refeito: a sessão antiga não serve
        item.pop("session")
    if item.get("session") and expired(item["publish_at"]):
        # horário vencido ficaria público na hora; antes de abrir outra sessão, vê se o envio já terminou
        item["video_id"] = youtube.finished(item["session"], size)
        if item["video_id"]:
            if item.get("thumbnail"):
                item["thumbnail_done"] = False
            return False
        del item["video_id"], item["session"], item["publish_at"]
    slot = (item.get("publish_at") if item.get("session") else None) or slot_for(item)
    body = youtube_text.body(item["song"], item["short"], item["number"], item["lyrics"], slot)

    def remember(session: str) -> None:
        item.update(session=session, publish_at=slot, size=size)
        save()

    # envia uma cópia: no Windows, um arquivo aberto no envio impediria o programa de refazer o vídeo
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(shutil.copy2(video, folder))
        item["video_id"] = youtube.upload(copy, body, item.get("session"), remember)
    item["publish_at"] = slot
    item.pop("rejected", None)
    if item.get("thumbnail"):
        item["thumbnail_done"] = False
    print(f"Enviado, fica público em {local_time(slot)}: {body['snippet']['title']}")
    return True


def send_thumbnail(item: dict) -> None:
    """Falha passageira deixa `thumbnail_done` em False para a próxima vez; recusa do YouTube desiste."""
    image = Path(item.get("thumbnail") or "-")
    if not image.is_file():
        return
    try:
        youtube.set_thumbnail(item["video_id"], image)
    except httpx.HTTPError as error:
        print(f"Aviso: a miniatura não foi enviada agora; fica para a próxima vez ({error})")
        return
    except RuntimeError as error:  # canal sem telefone verificado: o vídeo já está lá
        print(f"Aviso: a miniatura não foi aceita ({error})")
        status = getattr(error, "status", None)
        if status not in (400, 403, 404) or any(word in str(error) for word in AUTH_OR_LIMIT):
            return
    item["thumbnail_done"] = True
