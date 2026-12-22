# Gerador noturno: próxima letra livre -> música, capas e miniatura -> subpasta na entrada do Drive.
import argparse
import json
import os
import re
import shutil
from pathlib import Path

from dotenv import load_dotenv

from engine import media_api
from engine.songbook import Song, eligible, parse_docx, title_key
from engine.thumbnail import make_thumbnail

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output" / "gerador"
USED = WORK / "usadas.json"
# ordem de cópia: o MP3 vai por último, para o Drive automático não pegar a pasta pela metade
FILES = ("capa-16x9.jpg", "capa-9x16.jpg", "miniatura.jpg", "letra.txt", "musica.mp3")


def load_used() -> set[str]:
    """Arquivo quebrado gera erro de propósito: recomeçar do zero pagaria de novo por músicas já feitas."""
    return set(json.loads(USED.read_text(encoding="utf-8"))) if USED.exists() else set()


def save_used(used: set[str]) -> None:
    USED.parent.mkdir(parents=True, exist_ok=True)
    tmp = USED.with_suffix(".tmp")
    tmp.write_text(json.dumps(sorted(used), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, USED)


def folder_name(title: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip(" .")[:80] or "musica"


def build(song: Song) -> Path:
    """Gera o que falta na pasta de trabalho; o que já foi pago numa tentativa anterior é reaproveitado."""
    work = WORK / title_key(song.title).replace(" ", "-")[:80]
    work.mkdir(parents=True, exist_ok=True)
    steps = [("letra.txt", lambda: song.lyrics_text().encode("utf-8")),
             ("musica.mp3", lambda: media_api.generate_music(song, work / "musica.task")),
             ("capa-16x9.jpg", lambda: media_api.generate_image(song, "16x9")),
             ("capa-9x16.jpg", lambda: media_api.generate_image(song, "9x16"))]
    for name, make in steps:
        if not (work / name).exists():
            part = work / f"{name}.part"
            part.write_bytes(make())
            os.replace(part, work / name)
    channel = os.environ.get("CHANNEL_NAME", "").strip() or "Laço de Luz Música"
    make_thumbnail(work / "capa-16x9.jpg", song.title, channel, work / "miniatura.jpg")
    return work


def deliver(work: Path, inbox: Path, title: str) -> Path:
    target = inbox / folder_name(title)
    number = 2
    while target.exists():  # nunca sobrescreve uma pasta que já está no Drive
        target = inbox / f"{folder_name(title)} {number}"
        number += 1
    target.mkdir()
    for name in FILES:
        shutil.copyfile(work / name, target / name)
    return target


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Gera as próximas músicas do documento de letras.")
    parser.add_argument("--count", type=int, default=int(os.environ.get("SONGS_PER_RUN") or 1))
    parser.add_argument("--simular", action="store_true", help="só mostra as próximas músicas, sem gastar")
    args = parser.parse_args(argv)
    lyrics = Path(os.environ.get("LYRICS_DOCX", "").strip())
    if not lyrics.is_file():
        print("Erro: LYRICS_DOCX no .env não aponta para o arquivo .docx das letras.")
        return 1
    used = load_used()
    free = eligible(parse_docx(lyrics), used)
    print(f"{len(free)} letras livres.")
    chosen = free[:max(args.count, 0)]
    if args.simular:
        for song in chosen:
            print(f"- {song.title} ({song.theme})")
        return 0
    inbox = Path(os.environ.get("DRIVE_INPUT_DIR", "").strip() or "-")
    if not inbox.is_dir():
        print("Erro: DRIVE_INPUT_DIR não existe. O Google Drive está aberto?")
        return 1
    for song in chosen:
        try:
            target = deliver(build(song), inbox, song.title)
        except Exception as error:  # para na primeira falha: sem saldo ou sem chave, as próximas falhariam igual
            print(f"Erro em {song.title}: {error}")
            return 1
        used.add(title_key(song.title))
        save_used(used)
        print(f"Pronta: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
