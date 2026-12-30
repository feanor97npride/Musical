# Juntar os vídeos do mix: confere cada um e só recodifica a imagem quando eles não são iguais.
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

FPS = 25
SIZE = (1920, 1080)
RATE = 48000  # taxa do áudio do mix quando é preciso converter


@dataclass(frozen=True)
class Info:
    duration: float
    video: tuple  # codec, largura, altura, quadros por segundo, formato de cor
    audio: tuple  # codec, taxa, canais


def probe(video: Path) -> Info | None:
    """Dados do vídeo; None se o arquivo não puder ser lido (cópia vazia ou estragada)."""
    program = shutil.which("ffprobe")
    if not program:  # senão todo vídeo pareceria estragado
        raise RuntimeError("não encontrei o FFmpeg (ffprobe) neste computador: instale o FFmpeg e tente de novo")
    try:
        out = subprocess.run([program, "-v", "error", "-show_entries",
                              "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels:format=duration",
                              "-of", "json", str(video)], capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        streams = {stream["codec_type"]: stream for stream in data["streams"]}
        picture, sound = streams["video"], streams["audio"]
        return Info(float(data["format"]["duration"]),
                    tuple(picture.get(key) for key in ("codec_name", "width", "height", "r_frame_rate", "pix_fmt")),
                    tuple(sound.get(key) for key in ("codec_name", "sample_rate", "channels")))
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return None


def can_copy(infos: list[Info]) -> bool:
    """Imagem copiada sem recodificar só quando todos têm o mesmo formato, e é o do render atual."""
    first = infos[0]
    same = all(info.video == first.video and info.audio == first.audio for info in infos)
    return same and first.video[3] == f"{FPS}/1"


def _convert(videos: list[Path]) -> list[str]:
    """Argumentos do ffmpeg que igualam tamanho, quadros por segundo e áudio antes de juntar."""
    width, height = SIZE
    inputs, chains = [], []
    for number, video in enumerate(videos):
        inputs += ["-i", str(video)]
        chains.append(f"[{number}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                      f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},format=yuv420p[v{number}]")
        chains.append(f"[{number}:a]aresample={RATE},aformat=channel_layouts=stereo[a{number}]")
    pairs = "".join(f"[v{number}][a{number}]" for number in range(len(videos)))
    chains.append(f"{pairs}concat=n={len(videos)}:v=1:a=1[v][a]")
    return [*inputs, "-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
            "-crf", "23", "-maxrate", "8M", "-bufsize", "16M", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-colorspace", "bt709"]


def join(videos: list[Path], target: Path, copy: bool) -> None:
    """Junta os vídeos. Com `copy`, a imagem é copiada (rápido) e só o áudio é refeito, para não sair de sincronia."""
    listing = target.with_suffix(".txt")
    tmp = target.with_suffix(".tmp.mp4")
    if copy:
        escaped = (video.resolve().as_posix().replace("'", "'\\''") for video in videos)
        listing.write_text("\n".join(f"file '{path}'" for path in escaped), encoding="utf-8")
        source = ["-f", "concat", "-safe", "0", "-i", str(listing), "-c:v", "copy"]
    else:
        source = _convert(videos)
    try:
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *source,
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)], check=True)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
        listing.unlink(missing_ok=True)
