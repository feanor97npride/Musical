# Limites de envio: confere a senha e o tamanho antes de ler o corpo, e o tamanho de cada arquivo ao lê-lo.
import secrets
from collections.abc import Callable

from fastapi import HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

MAX_BYTES = 25 * 1024 * 1024  # MP3
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # imagem de fundo
MAX_VIDEO_BYTES = 100 * 1024 * 1024  # vídeo com a música (MP4)
MAX_REQUEST = 110 * 1024 * 1024  # shortcut: vídeo + letra num envio; subir se o vídeo passar de 100 MB
TOO_BIG = "envio grande demais: o limite é 110 MB"
WRONG_PASSWORD = "senha de acesso incorreta"


def token_ok(sent: str | None, expected: str) -> bool:
    """Sem senha configurada, tudo passa. compare_digest em bytes: senha com acento não dá erro 500."""
    return not expected or secrets.compare_digest((sent or "").encode("utf-8"), expected.encode("utf-8"))


async def read_limited(upload: UploadFile, limit: int = MAX_BYTES) -> bytes:
    data = bytearray()
    while chunk := await upload.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413, f"o arquivo passa do limite de {limit // (1024 * 1024)} MB")
    return bytes(data)


class UploadGuard:
    """Middleware ASGI dos envios (POST). O FastAPI grava o formulário em disco antes de chamar a rota,
    então a senha e o tamanho têm de ser conferidos aqui, antes disso."""

    def __init__(self, app: Callable, allowed: Callable[[str | None], bool]) -> None:
        self.app = app
        self.allowed = allowed

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        if not self.allowed(headers.get("x-access-token")):
            return await JSONResponse({"detail": WRONG_PASSWORD}, status_code=401)(scope, receive, send)
        size = headers.get("content-length", "0")
        if size.isdigit() and int(size) > MAX_REQUEST:
            return await JSONResponse({"detail": TOO_BIG}, status_code=413)(scope, receive, send)
        read = 0

        async def counted() -> dict:  # envio sem Content-Length (chunked): conta o que chega
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > MAX_REQUEST:
                raise HTTPException(413, TOO_BIG)
            return message

        await self.app(scope, counted, send)
