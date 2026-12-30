# Envio automático ao YouTube (YOUTUBE_AUTO=1): avisa o dono quando falha e tenta de novo de tempos em tempos.
import logging
import time
from pathlib import Path

from engine import publish
from web import telegram

logger = logging.getLogger(__name__)
INTERVAL = 30 * 60  # segundos entre as tentativas


def _notice() -> Path:
    """Guarda o tipo da falha já avisada, para não repetir a mensagem a cada tentativa (nem ao reiniciar)."""
    return publish.QUEUE.with_name("aviso.txt")


def _rejected(item: dict, error: Exception) -> None:
    telegram.send(f"O YouTube recusou o vídeo {item['key']} e ele não será reenviado sozinho: {error}")


def _explain(error: Exception) -> str:
    if "invalid_grant" in str(error) or "--login" in str(error):
        return "o YouTube não aceitou a autorização: rode publicar.bat --login"
    return (f"não consegui enviar ao YouTube ({str(error)[:300]}). Com o programa aberto, tento de novo "
            "a cada 30 minutos; ou rode publicar.bat")


def send() -> str | None:
    """Envia o que está na fila. Devolve o texto da falha, se houver."""
    try:
        publish.publish_pending(on_rejected=_rejected)
    except publish.Busy:
        return None
    except Exception as error:
        logger.exception("não consegui enviar ao YouTube")
        text, kind = _explain(error), f"{type(error).__name__} {getattr(error, 'status', '')}"
        notice = _notice()
        if (not notice.exists() or notice.read_text(encoding="utf-8") != kind) and telegram.send(text):
            notice.parent.mkdir(parents=True, exist_ok=True)
            notice.write_text(kind, encoding="utf-8")
        return text
    _notice().unlink(missing_ok=True)
    return None


def watch() -> None:
    while True:
        time.sleep(INTERVAL)
        try:
            send()
        except Exception:  # disco ou aviso com problema não pode matar a nova tentativa
            logger.exception("erro na nova tentativa de envio ao YouTube")
