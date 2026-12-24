# Mix: junta vídeos completos (16:9) num vídeo longo, com um capítulo por música, e põe na fila do YouTube.
import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from engine import publish
from engine.names import clean_name

ROOT = publish.ROOT
OUTPUT = ROOT / "output"
MIX_DIR = OUTPUT / "mix"
MAX_SONGS = 12
MIN_SONGS = 3  # o YouTube só cria capítulos com três ou mais


def used() -> set[str]:
    """Músicas que já entraram em algum mix."""
    state = MIX_DIR / "mix.json"
    return set(json.loads(state.read_text(encoding="utf-8"))) if state.exists() else set()


def drive_names() -> dict[str, str]:
    """Nome com acentos de cada música da pasta do Drive, pela forma curta."""
    inbox = os.environ.get("DRIVE_INPUT_DIR", "").strip()
    if not inbox or not Path(inbox).is_dir():
        return {}
    return {clean_name(folder.name): folder.name for folder in Path(inbox).iterdir() if folder.is_dir()}


def songs() -> list[tuple[str, Path]]:
    """(nome curto, vídeo) de cada música com vídeo completo, a mais nova primeiro."""
    known = drive_names()
    found: dict[str, Path] = {}
    videos = OUTPUT.glob("*/para-postar/*-16x9.mp4")
    for video in sorted(videos, key=lambda path: path.stat().st_mtime, reverse=True):
        slug = video.parent.parent.name.rsplit("-", 1)[0]  # tira o código do fim da pasta
        if not known or slug in known:  # com a pasta do Drive, vídeos de teste do site ficam de fora
            found.setdefault(slug, video)
    return list(found.items())


def title_of(slug: str) -> str:
    return drive_names().get(slug) or slug.replace("-", " ").title()


def duration(video: Path) -> float:
    out = subprocess.run([shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def join(videos: list[Path], target: Path) -> None:
    """Copia a imagem sem recodificar (rápido) e refaz só o áudio, para não sair de sincronia."""
    listing = target.with_suffix(".txt")
    escaped = (video.resolve().as_posix().replace("'", "'\\''") for video in videos)
    lines = (f"file '{path}'" for path in escaped)
    listing.write_text("\n".join(lines), encoding="utf-8")
    tmp = target.with_suffix(".tmp.mp4")
    try:
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat",
                        "-safe", "0", "-i", str(listing), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(tmp)], check=True)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
        listing.unlink(missing_ok=True)


def make(chosen: list[tuple[str, Path]]) -> Path:
    """Monta o vídeo, coloca na fila do YouTube e marca as músicas como usadas."""
    MIX_DIR.mkdir(parents=True, exist_ok=True)
    target = MIX_DIR / f"mix-{datetime.now():%Y%m%d-%H%M%S}.mp4"
    titles = [title_of(slug) for slug, _ in chosen]
    starts, total = [], 0.0
    for _, video in chosen:
        starts.append(int(total))
        total += duration(video)
    join([video for _, video in chosen], target)
    publish.add_mix(target, titles, starts)
    marked = used() | {slug for slug, _ in chosen}
    (MIX_DIR / "mix.json").write_text(json.dumps(sorted(marked)), encoding="utf-8")
    return target


def auto() -> Path | None:
    """Com MIX_AUTO=N no .env, faz um mix sempre que houver N músicas que ainda não entraram em nenhum."""
    value = os.environ.get("MIX_AUTO", "").strip()
    if not value.isdigit() or int(value) <= 0:
        return None
    size = max(int(value), MIN_SONGS)
    done = used()
    new = [song for song in songs() if song[0] not in done]
    return make(new[::-1][:size]) if len(new) >= size else None


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Junta os vídeos completos num mix.")
    parser.add_argument("--max", type=int, default=MAX_SONGS, help="máximo de músicas")
    parser.add_argument("--simular", action="store_true", help="só mostra as músicas que entrariam")
    args = parser.parse_args(argv)
    done = used()
    # as que ainda não entraram em mix vêm primeiro
    chosen = sorted(songs(), key=lambda song: song[0] in done)[:args.max]
    if len(chosen) < MIN_SONGS:
        print(f"Só há {len(chosen)} música(s) com vídeo completo. O mix precisa de pelo menos {MIN_SONGS}.")
        return 1
    for number, (slug, _) in enumerate(chosen, 1):
        print(f"{number}. {title_of(slug)}")
    if args.simular:
        return 0
    try:
        print(f"Mix pronto: {make(chosen)}")
        if publish.auto_enabled():
            publish.publish_pending()
        else:
            print("Para enviar ao YouTube, rode publicar.bat.")
    except publish.Busy as busy:  # o programa aberto já está enviando e leva o mix junto
        print(busy)
    except Exception as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
