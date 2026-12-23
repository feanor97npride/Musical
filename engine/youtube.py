# Acesso ao YouTube: autorização da conta (uma vez), envio retomável do vídeo e miniatura.
import base64
import hashlib
import json
import os
import secrets
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
TOKEN = ROOT / "output" / "youtube" / "token.json"  # fora do Git
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
TIMEOUT = 900.0
# motivos de um erro 400 que são do próprio vídeo; qualquer outro erro é tratado como da conta
VIDEO_REASONS = ("invalidTitle", "invalidDescription", "invalidTags", "invalidVideoMetadata", "invalidFilename",
                 "invalidPublishAt", "invalidCategoryId", "mediaBodyRequired")


class YouTubeError(RuntimeError):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(f"YouTube respondeu {status}: {text[:300]}")
        self.status, self.text = status, text

    def rejects_video(self) -> bool:
        return self.status == 400 and any(reason in self.text for reason in VIDEO_REASONS)


def client_data() -> dict:
    """Arquivo baixado do Google Cloud (cliente do tipo "App para computador")."""
    path = ROOT / (os.environ.get("YOUTUBE_CLIENT_FILE", "").strip() or "youtube_client.json")
    if not path.is_file():
        raise RuntimeError(f"falta o arquivo {path.name} na pasta do programa (veja docs/YOUTUBE.md)")
    return json.loads(path.read_text(encoding="utf-8"))["installed"]


def _check(response: httpx.Response) -> None:
    if response.status_code >= 400:
        raise YouTubeError(response.status_code, response.text)


def _token_request(data: dict) -> dict:
    client = client_data()
    response = httpx.post(TOKEN_URL, data={"client_id": client["client_id"],
                                           "client_secret": client["client_secret"], **data}, timeout=60)
    _check(response)
    return response.json()


def _wait_code(url_for: Callable[[str], str], state: str) -> tuple[str, str]:
    """Abre o navegador e espera o Google devolver o código para um endereço local."""
    answer: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            query = parse_qs(urlparse(self.path).query)
            if query.get("state") == [state]:
                answer.update({key: values[0] for key, values in query.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Pronto. Pode fechar esta aba e voltar ao programa.".encode())

        def log_message(self, *args: object) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        redirect = f"http://127.0.0.1:{server.server_port}"
        url = url_for(redirect)
        print(f"Abrindo o navegador. Se não abrir, copie este endereço:\n{url}")
        webbrowser.open(url)
        while not answer:
            server.handle_request()
    if "code" not in answer:
        raise RuntimeError(f"a autorização foi recusada: {answer.get('error', 'sem código')}")
    return answer["code"], redirect


def login() -> None:
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    code, redirect = _wait_code(lambda redirect: f"{AUTH_URL}?" + urlencode({
        "client_id": client_data()["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent"}), state)
    data = _token_request({"code": code, "code_verifier": verifier, "redirect_uri": redirect,
                           "grant_type": "authorization_code"})
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(json.dumps({"refresh_token": data["refresh_token"]}), encoding="utf-8")


def access_token() -> str:
    if not TOKEN.is_file():
        raise RuntimeError("o YouTube ainda não foi autorizado: rode python -m engine.publish --login")
    refresh = json.loads(TOKEN.read_text(encoding="utf-8"))["refresh_token"]
    return _token_request({"refresh_token": refresh, "grant_type": "refresh_token"})["access_token"]


def _resume_point(session: str, headers: dict, size: int) -> tuple[str | None, int]:
    """(id do vídeo, se o envio já tinha terminado; de qual byte continuar). -1 = a sessão venceu."""
    response = httpx.put(session, headers={**headers, "Content-Range": f"bytes */{size}"}, timeout=60)
    if response.status_code in (200, 201):
        return response.json()["id"], size
    if response.status_code == 308:
        received = response.headers.get("Range")
        return None, int(received.rsplit("-", 1)[1]) + 1 if received else 0
    if response.status_code in (404, 410):
        return None, -1
    _check(response)
    raise RuntimeError(f"resposta inesperada do YouTube: {response.status_code}")


def finished(session: str, size: int) -> str | None:
    """Id do vídeo, se o envio desta sessão já tinha terminado; None se não terminou ou a sessão venceu."""
    return _resume_point(session, {"Authorization": f"Bearer {access_token()}"}, size)[0]


def upload(video: Path, body: dict, session: str | None, remember: Callable[[str], None]) -> str:
    """Envia o vídeo e devolve o id. `remember` guarda a sessão: tentar de novo não duplica o vídeo."""
    size = video.stat().st_size
    headers = {"Authorization": f"Bearer {access_token()}"}
    start = -1
    if session:
        video_id, start = _resume_point(session, headers, size)
        if video_id:
            return video_id
    if start < 0:
        response = httpx.post(f"{UPLOAD_URL}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                              headers={**headers, "X-Upload-Content-Length": str(size),
                                       "X-Upload-Content-Type": "video/mp4"}, json=body, timeout=60)
        _check(response)
        session, start = response.headers["Location"], 0
        remember(session)
    with video.open("rb") as file:
        file.seek(start)
        extra = {"Content-Type": "video/mp4", "Content-Length": str(size - start)}
        if start:
            extra["Content-Range"] = f"bytes {start}-{size - 1}/{size}"
        response = httpx.put(session, headers={**headers, **extra},
                             content=iter(lambda: file.read(1024 * 1024), b""), timeout=TIMEOUT)
    _check(response)
    return response.json()["id"]


def set_thumbnail(video_id: str, image: Path) -> None:
    response = httpx.post(f"{UPLOAD_URL}/thumbnails/set", params={"videoId": video_id, "uploadType": "media"},
                          headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "image/jpeg"},
                          content=image.read_bytes(), timeout=TIMEOUT)
    _check(response)
