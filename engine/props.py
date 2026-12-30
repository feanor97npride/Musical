# build_props(): monta o props.json do Remotion e copia o áudio para renderer/public/audio/.
import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

from engine.names import clean_name
from engine.schema import validate_song

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_AUDIO = ROOT / "renderer" / "public" / "audio"
PUBLIC_BG = ROOT / "renderer" / "public" / "bg"
SUBTITLE_STYLES = {"highlight", "oneword", "karaoke"}
BACKGROUNDS = {"solid", "gradient", "aurora", "aurora-gl", "sunrise", "image", "video"}
KEEP_DAYS = 7  # shortcut: cópias em renderer/public ficam 7 dias (para renderizar à mão); o Remotion copia a pasta toda


def _prune(folder: Path) -> None:
    """Apaga cópias antigas. São só cópias: cada rodada copia de novo o que precisa."""
    limit = time.time() - KEEP_DAYS * 24 * 60 * 60
    for path in folder.iterdir():
        try:
            if path.is_file() and path.name != ".gitkeep" and path.stat().st_mtime < limit:
                path.unlink()
        except OSError:  # arquivo em uso (Windows) ou já apagado: a limpeza não pode derrubar o vídeo
            pass


def shift_song(song: dict, offset: float) -> None:
    """Desloca todos os tempos (legenda adiantada ou atrasada), sem sair da duração da música."""
    if not offset:
        return
    end = song["audio"]["duration"]
    for line in song["lines"]:
        for item in (line, *line["words"]):
            item["start"], item["end"] = (round(min(max(item[key] + offset, 0), end), 3) for key in ("start", "end"))


def build_props(song_path: Path, audio_path: Path, subtitle: str = "highlight", background: str = "gradient",
                clip: tuple[float, float] | None = None, public_audio: Path = PUBLIC_AUDIO,
                background_image: Path | None = None, public_bg: Path = PUBLIC_BG, fmt: str = "vertical",
                title: str | None = None, offset: float = 0.0) -> dict:
    song = json.loads(song_path.read_text(encoding="utf-8"))
    errors = validate_song(song)
    if errors:
        raise ValueError("song.json inválido: " + "; ".join(errors))
    if subtitle not in SUBTITLE_STYLES:
        raise ValueError(f"estilo de legenda desconhecido: {subtitle}")
    if background not in BACKGROUNDS:
        raise ValueError(f"fundo desconhecido: {background}")
    if background in ("image", "video") and (background_image is None or not background_image.exists()):
        raise ValueError(f"fundo {background} sem o arquivo enviado")
    if clip is not None and not 0 <= clip[0] < clip[1] <= song["audio"]["duration"]:
        raise ValueError("clip fora da duração da música")
    if offset:
        shift_song(song, offset)
    name = _audio_name(audio_path, song)
    public_audio.mkdir(parents=True, exist_ok=True)
    _prune(public_audio)
    shutil.copyfile(audio_path, public_audio / name)
    props = {
        "song": song,
        "audioFile": f"audio/{name}",
        "style": {"subtitle": subtitle, "background": background},
        "clip": {"start": clip[0], "end": clip[1]} if clip else None,
    }
    if fmt == "horizontal":
        props["format"] = "horizontal"  # ausente = vertical, para os props antigos continuarem iguais
    if title:
        props["title"] = title  # ausente = sem título na tela (props antigos)
    if background in ("image", "video"):
        # o nome vem do conteúdo: trocar a imagem muda o props, e o cache do vídeo percebe; 16:9 leva sufixo próprio
        suffix = "-16x9" if fmt == "horizontal" else ""
        ext = background_image.suffix.lower()  # .jpg/.png na imagem; .mp4 no vídeo cortado
        with background_image.open("rb") as file:
            digest = hashlib.file_digest(file, "sha1").hexdigest()[:8] if hasattr(hashlib, "file_digest") \
                else hashlib.sha1(file.read()).hexdigest()[:8]  # file_digest só existe no Python 3.11+
        bg_name = f"{clean_name(background_image.parent.name)}{suffix}-{digest}{ext}"
        public_bg.mkdir(parents=True, exist_ok=True)
        _prune(public_bg)
        shutil.copyfile(background_image, public_bg / bg_name)
        props["backgroundFile"] = f"bg/{bg_name}"
        props["backgroundKind"] = background  # "image" ou "video": o renderer escolhe o componente
    return props


def _audio_name(audio_path: Path, song: dict) -> str:
    stem = clean_name(audio_path.stem)
    lyrics = "\n".join(line["text"] for line in song["lines"])
    digest = hashlib.sha1(audio_path.read_bytes() + lyrics.encode("utf-8")).hexdigest()[:8]
    return f"{stem}-{digest}{audio_path.suffix.lower()}"


def parse_clip(text: str) -> tuple[float, float]:
    start, end = text.split(":")
    return float(start), float(end)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monta o props.json do Remotion")
    parser.add_argument("--song", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--style", default="highlight", help="highlight, oneword ou karaoke")
    parser.add_argument("--background", default="gradient", help="gradient, solid, aurora, aurora-gl ou sunrise")
    parser.add_argument("--clip", type=parse_clip, default=None, help="início:fim em segundos, ex.: 30:75")
    parser.add_argument("--out", type=Path, required=True, help="caminho do props.json")
    args = parser.parse_args(argv)
    try:
        props = build_props(args.song, args.audio, args.style, args.background, args.clip)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"props gravado em {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
