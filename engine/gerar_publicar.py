# Um clique: gera a música, espera o programa (iniciar.bat) montar os vídeos e envia ao YouTube.
import os
import socket
import time
from pathlib import Path

from dotenv import load_dotenv

from engine import generate, publish
from web import drive_auto
from web.launcher.checks import DEFAULT_PORT

ROOT = generate.ROOT
LIMIT = 3 * 60 * 60  # segundos de espera pelos vídeos antes de desistir
PAUSE = 30


def server_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(os.environ.get("PORT") or DEFAULT_PORT)), timeout=3):
            return True
    except (OSError, ValueError):
        return False


def ready(inbox: Path) -> set[str]:
    """Pastas do Drive que já têm a música."""
    return {folder.name for folder in inbox.iterdir() if (folder / "musica.mp3").is_file()}


def wait_videos(songs: set[str]) -> bool:
    """O Drive automático só anota a pasta quando todos os vídeos dela terminam (com ou sem erro)."""
    end = time.monotonic() + LIMIT
    while not songs <= set(drive_auto.load_state() or {}):
        if time.monotonic() > end:
            return False
        time.sleep(PAUSE)
    time.sleep(PAUSE)  # folga para o último vídeo entrar na fila do YouTube
    return True


def send() -> None:
    """Se o programa aberto já está enviando, espera a vez dele acabar."""
    while True:
        try:
            publish.publish_pending()
            return
        except publish.Busy:
            time.sleep(PAUSE)


def main() -> int:
    load_dotenv(ROOT / ".env")
    inbox = Path(os.environ.get("DRIVE_INPUT_DIR", "").strip() or "-")
    # tudo conferido antes de gerar: sem isso o dinheiro seria gasto e os vídeos não sairiam
    if not inbox.is_dir():
        print("Erro: a pasta de entrada do Drive (DRIVE_INPUT_DIR) não existe. O Google Drive está aberto?")
        return 1
    if not drive_auto.enabled():
        print("Erro: falta DRIVE_AUTO=1 no .env.")
        return 1
    if not server_open():
        print("Erro: abra o iniciar.bat primeiro e espere o site carregar.")
        return 1
    before = ready(inbox)
    print("Gerando a música e as capas (alguns minutos)...")
    generate.main([])
    songs = ready(inbox) - before
    if not songs:
        print("Nenhuma música nova: nada para publicar.")
        return 1
    print("Esperando os vídeos ficarem prontos. Deixe esta janela e o iniciar.bat abertos...")
    if not wait_videos(songs):
        print("Os vídeos demoraram demais. Veja a janela do iniciar.bat; depois rode publicar.bat.")
        return 1
    try:
        send()
    except Exception as error:
        print(f"Erro ao enviar: {error}. Rode publicar.bat para tentar de novo.")
        return 1
    items = publish.load()
    missing = {song for song in songs
               if not any(item["song"] == song for item in items)
               or any(item["song"] == song and not item.get("video_id") for item in items)}
    if missing:
        print(f"Atenção: nem tudo foi publicado de {', '.join(sorted(missing))}. Veja a janela do iniciar.bat.")
        return 1
    print("Tudo gerado e agendado no YouTube.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
