# Capa para postar: um quadro do refrão com o título, feito pela composição Capa do Remotion (npm run still).
import json
import os
import shutil
import subprocess
from pathlib import Path

from engine.export import export_all, exported_path

ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "renderer"
FPS = 25  # igual ao FPS de renderer/src/Root.tsx


def cover_frame(song: dict, clip: tuple[float, float] | None) -> int:
    """Quadro da capa: meio do primeiro refrão do trecho; sem refrão nele, um terço do trecho. Sempre dentro do vídeo."""
    start, end = clip if clip else (0.0, song["audio"]["duration"])
    middles = [(line["start"] + line["end"]) / 2 for line in song["lines"] if line["section"] == "chorus"]
    t = next((middle for middle in middles if start <= middle < end), start + (end - start) / 3)
    last = round((end - start) * FPS) - 1  # o último quadro que existe no vídeo
    return min(max(round((t - start) * FPS), 0), last)


def cover_path(video: Path, audio: Path) -> Path:
    """Capa de postar ao lado da cópia do vídeo: mesmo nome, com .jpg."""
    return exported_path(video, audio).with_suffix(".jpg")


def make_cover(video: Path, audio: Path, props: Path, clip: tuple[float, float] | None, force: bool) -> str | None:
    """Gera a capa de um vídeo. Pula quando a capa é mais nova que o props usado no render."""
    dst = cover_path(video, audio)
    if dst.exists() and dst.stat().st_mtime >= props.stat().st_mtime and not force:
        return "pulado (cache)"
    # o props tem os tempos que foram para o vídeo (com --offset); o song.json é a reserva
    song = json.loads(props.read_text(encoding="utf-8")).get("song") \
        or json.loads((video.parent / "song.json").read_text(encoding="utf-8"))
    npm = shutil.which("npm")  # no Windows é npm.CMD; sem o caminho completo o Windows não acha
    if npm is None:
        raise RuntimeError("npm não encontrado: instale o Node.js 18 ou superior")
    dst.parent.mkdir(exist_ok=True)
    tmp = dst.with_suffix(".tmp.jpg")
    try:
        subprocess.run([npm, "run", "still", "--", str(props), str(tmp), str(cover_frame(song, clip))], cwd=RENDERER, check=True)
        os.replace(tmp, dst)  # só troca a capa antiga quando o render terminou sem erro
    finally:
        tmp.unlink(missing_ok=True)
    return None


def export_with_cover(args, items: list[tuple[Path, str, Path, tuple[float, float] | None]]) -> str | None:
    """Cópia para postar e capa de cada vídeo. Sem --export, não faz nada (igual ao export_all)."""
    notes = export_all(args, [(video, variant) for video, variant, _, _ in items])
    if not args.export:
        return notes  # "desligado (sem --export)"
    covers = [make_cover(video, args.audio, props, clip, args.force) for video, _, props, clip in items]
    return "pulado (cache)" if notes and all(covers) else None
