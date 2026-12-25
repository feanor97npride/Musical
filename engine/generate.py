# Gerador noturno: próxima letra livre -> música, capas e miniatura -> subpasta na entrada do Drive.
import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from dotenv import load_dotenv

from engine import media_api
from engine.songbook import Song, eligible, parse_docx, title_key
from engine.thumbnail import make_thumbnail
from web import telegram

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output" / "gerador"
USED = WORK / "usadas.json"
MAX_REFUSED = 3  # por noite: várias recusas seguidas indicam um problema que não é da letra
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


def work_dir(song: Song) -> Path:
    return WORK / title_key(song.title).replace(" ", "-")[:80]


def _version(song: Song) -> str:
    # apagar o musica.task (pagar de novo, depois de um pedido sumido) também devolve a letra à frente da fila
    asked = (work_dir(song) / "musica.task").exists()
    text = f"{song.theme}|{song.style}|{song.lyrics_text()}|{asked}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _refused() -> dict[str, str]:
    path = USED.with_name("recusadas.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def queue_order(free: list[Song]) -> list[Song]:
    """Letra recusada vai para o fim da fila até o texto dela mudar no documento."""
    refused = _refused()
    return sorted(free, key=lambda song: refused.get(title_key(song.title)) == _version(song))


def remember_refusal(song: Song) -> None:
    refused = {**_refused(), title_key(song.title): _version(song)}
    path = USED.with_name("recusadas.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(refused, ensure_ascii=False, indent=2), encoding="utf-8")


def build(song: Song) -> Path:
    """Gera o que falta na pasta de trabalho; o que já foi pago numa tentativa anterior é reaproveitado."""
    work = work_dir(song)
    work.mkdir(parents=True, exist_ok=True)
    if not (work / "letra.txt").exists() or not ((work / "musica.mp3").exists() or (work / "musica.task").exists()):
        (work / "letra.txt").write_bytes(song.lyrics_text().encode("utf-8"))  # depois do pedido pago, não muda mais
    steps = [("musica.mp3", lambda: media_api.generate_music(song, work / "musica.task")),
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
    note = work / "entrega.json"  # anota a pasta antes de criar: uma nova tentativa continua nela
    target = Path(json.loads(note.read_text(encoding="utf-8"))["target"]) if note.exists() else None
    if target is None or target.parent != inbox:
        target = inbox / folder_name(title)
        number = 2
        while target.exists():  # nunca sobrescreve uma pasta que já está no Drive
            target = inbox / f"{folder_name(title)} {number}"
            number += 1
        note.write_text(json.dumps({"target": str(target)}), encoding="utf-8")
    target.mkdir(exist_ok=True)
    if (target / "musica.mp3").exists():  # já estava completa: copiar de novo geraria outro vídeo
        return target
    for name in FILES:  # o MP3 só ganha o nome final depois de inteiro
        copy = target / (f"{name}.part" if name == "musica.mp3" else name)
        shutil.copyfile(work / name, copy)
    os.replace(target / "musica.mp3.part", target / "musica.mp3")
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
    free, count = queue_order(free), max(args.count, 0)
    if args.simular:
        for song in free[:count]:
            print(f"- {song.title} ({song.theme})")
        return 0
    inbox = Path(os.environ.get("DRIVE_INPUT_DIR", "").strip() or "-")
    if not inbox.is_dir():
        print("Erro: DRIVE_INPUT_DIR não existe. O Google Drive está aberto?")
        return 1
    made, errors = 0, []
    for song in free:
        if made >= count or len(errors) >= MAX_REFUSED:
            break
        try:
            target = deliver(build(song), inbox, song.title)
        except media_api.SongRefused as error:
            errors.append(f"{song.title}: {error}")
            print(f"Erro em {errors[-1]}")
            remember_refusal(song)
            if (work_dir(song) / "musica.mp3").exists():  # a música foi paga: não paga outra nesta noite
                errors.append(f"A música já paga está guardada em {work_dir(song)}; "
                              "a letra volta à fila quando você mudar o texto dela no documento.")
                break
            continue
        except Exception as error:  # na dúvida para: sem saldo ou sem chave, as próximas falhariam igual
            errors.append(f"{song.title}: {error}")
            print(f"Erro em {errors[-1]}")
            break
        used.add(title_key(song.title))
        save_used(used)
        (work_dir(song) / "entrega.json").unlink(missing_ok=True)
        made += 1
        print(f"Pronta: {target}")
    if errors:
        telegram.send(f"Gerador noturno: {made} música(s) pronta(s).\n" + "\n".join(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
