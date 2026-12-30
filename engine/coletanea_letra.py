# Letra por cima da coletânea já pronta: acha o tempo de cada verso e grava uma cópia do vídeo com a letra.
import argparse
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

from engine import coletanea_legenda as subtitle
from engine import coletanea_video as video
from engine.coletanea import FOLDER, chapters_of, song_starts
from engine.coletanea_ordem import in_order, title_of
from engine.lyrics import read_lyrics_file
from engine.names import clean_name
from engine.schema import valid_song_file, write_song

OUTPUT = Path(__file__).resolve().parents[1] / "output"
SAME = 1.0  # segundos: a duração anotada no song.json difere um pouco da medida no MP3
SUFFIX = "-letra"


def _load(path: Path, duration: float) -> list[dict] | None:
    """Versos do song.json, se ele for desta mesma gravação (mesma duração)."""
    if not valid_song_file(path):
        return None
    song = json.loads(path.read_text(encoding="utf-8"))
    return song["lines"] if abs(song["audio"]["duration"] - duration) <= SAME else None


def saved_lines(song: Path, title: str, duration: float) -> list[dict] | None:
    """Versos que o programa já guardou ao fazer o vídeo desta música. Havendo mais de um, vale o mais novo."""
    names = {clean_name(song.stem), clean_name(title)}
    found = [path for path in OUTPUT.glob("*/song.json") if re.sub(r"-[0-9a-f]{8}$", "", path.parent.name) in names]
    for path in sorted(found, key=lambda path: path.stat().st_mtime, reverse=True):
        if lines := _load(path, duration):
            return lines
    return None


def tag_lyrics(song: Path) -> str:
    """Letra guardada dentro do MP3 (o Suno faz isso), sem as anotações de quem pediu a música."""
    done = video._run("ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(song))
    try:
        tags = json.loads(done.stdout).get("format", {}).get("tags", {})
    except ValueError:
        return ""
    text = next((value for key, value in tags.items() if key.lower().startswith("lyrics")), "")
    text = re.sub(r"(?m)^(\s*\[[^\]]*\]).*$", r"\1", text)  # "[Intro] (piano suave)" não é verso
    return re.sub(r"(?i)\s*\((fade|instrumental)[^)]*\)", "", text).strip()


def text_file(folder: Path, title: str) -> Path:
    return folder / (re.sub(r'[<>:"/\\|?*.]', "", title).strip() + ".txt")


def written_lines(song: Path, title: str, duration: float, folder: Path) -> list[dict] | None:
    """Versos a partir da letra em texto. Sem texto nenhum, tira a letra do áudio, para revisar, e devolve None."""
    text, timed = text_file(folder, title), text_file(folder, title).with_suffix(".json")
    model = os.getenv("WHISPER_MODEL", "small")
    if not text.exists():
        folder.mkdir(parents=True, exist_ok=True)
        if lyrics := tag_lyrics(song):
            text.write_text(lyrics + "\n", encoding="utf-8")
        else:
            from engine import transcribe  # só aqui: carregar o modelo de voz demora
            print(f"Tirando do áudio a letra de {title}. Pode levar alguns minutos...")
            if transcribe.main(["--audio", str(song), "--out", str(text), "--model", model]):
                raise RuntimeError(f"não consegui tirar a letra de {title} do áudio: escreva a letra em {text}")
            return None
    if timed.exists() and timed.stat().st_mtime >= text.stat().st_mtime and (lines := _load(timed, duration)):
        return lines
    from engine import align
    print(f"Achando o tempo de cada verso de {title}. Pode levar alguns minutos...")
    result = align.align(song, read_lyrics_file(text), model_name=model)
    if result.warning:
        print(result.warning)
    write_song(timed, result.to_dict())
    return result.to_dict()["lines"]


def latest(folder: Path) -> Path:
    found = [path for path in folder.glob("coletanea-*.mp4") if not path.stem.endswith((SUFFIX, ".tmp"))]
    if not found:
        raise RuntimeError("não achei a coletânea pronta: rode o coletanea.bat primeiro")
    return max(found, key=lambda path: path.stat().st_mtime)


def add_lyrics(folder: Path) -> Path | None:
    """Grava a cópia com letra da coletânea mais nova. None se antes for preciso revisar alguma letra."""
    source = latest(folder / "pronto")
    songs = in_order(folder / "musicas", folder / "ordem.txt")
    titles = [title_of(song, folder / "ordem.txt") for song in songs]
    print(f"Vídeo: {source.name}\nConferindo as músicas...")
    durations = [video.measure(song)[0] for song in songs]
    starts = song_starts(durations)
    if source.with_suffix(".txt").read_text(encoding="utf-8").strip() != chapters_of(starts, titles):
        raise RuntimeError("as músicas ou a ordem mudaram depois que o vídeo foi feito: rode o coletanea.bat de novo")
    verses, review = [], []
    for song, title, duration, start in zip(songs, titles, durations, starts):
        lines = saved_lines(song, title, duration) or written_lines(song, title, duration, folder / "letras")
        if lines is None:
            review.append(title)
        else:
            print(f"Letra pronta: {title}")
            verses += subtitle.on_timeline(lines, start, start + duration)
    if review:
        print("\nFalta você conferir a letra destas músicas, que saiu do áudio e pode ter palavras erradas:",
              *(f"- {text_file(folder / 'letras', title)}" for title in review),
              "Abra, corrija, salve e rode de novo.", sep="\n")
        return None
    target = source.with_name(f"{source.stem}{SUFFIX}.mp4")
    print("Gravando a letra no vídeo. Deixe a janela aberta...")
    subtitle.burn(source, verses, starts[-1] + durations[-1], target)
    return target


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Grava a letra das músicas por cima da coletânea já pronta.")
    parser.add_argument("--pasta", type=Path, default=FOLDER, help="pasta com as subpastas musicas e pronto")
    try:
        target = add_lyrics(parser.parse_args(argv).pasta)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Erro: {error}")
        return 1
    if target:
        print(f"Vídeo com letra pronto: {target}\nO vídeo sem letra continua guardado. Nada foi enviado ao YouTube.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
