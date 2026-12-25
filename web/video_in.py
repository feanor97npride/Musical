# Vídeo enviado com a música: confere o som, tira o MP3 e cria o job. O corte do fundo roda depois, na fila.
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from web.jobs import UPLOADS, Job, JobQueue

PROBE_TIMEOUT = 60  # segundos
AUDIO_TIMEOUT = 5 * 60  # segundos


def _tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"{name} não encontrado no PATH")
    return path


def has_audio(video: Path) -> bool:
    """True se o vídeo tem pelo menos uma faixa de áudio."""
    out = subprocess.run([_tool("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "csv=p=0", str(video)], capture_output=True, text=True, timeout=PROBE_TIMEOUT)
    if out.returncode != 0:  # arquivo que o ffprobe não entende não é um vídeo
        raise ValueError("o arquivo enviado não é um vídeo MP4 válido")
    return bool(out.stdout.strip())


def extract_audio(video: Path, mp3: Path) -> None:
    """Grava o som do vídeo como MP3 (192 kbps), sem o vídeo."""
    subprocess.run([_tool("ffmpeg"), "-y", "-loglevel", "error", "-i", str(video), "-vn",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(mp3)], check=True, timeout=AUDIO_TIMEOUT)


def create_from_video(queue: JobQueue, data: bytes, filename: str, lyrics: str, style: str, background: str, clip,
                      cuts, video_format: str, texts, image: tuple[bytes, str] | None) -> Job:
    """O som vira o MP3 do job. Só com o fundo "video" o original é guardado no job, para a fila cortar."""
    folder = UPLOADS / uuid4().hex  # pasta temporária do envio
    folder.mkdir(parents=True)
    try:
        source, mp3 = folder / "video-original.mp4", folder / "musica-do-video.mp3"
        source.write_bytes(data)
        if not has_audio(source):
            raise ValueError("o vídeo não tem faixa de som: envie um vídeo com a música ou um MP3")
        extract_audio(source, mp3)
        return queue.create(Path(filename).stem + ".mp3", mp3.read_bytes(), lyrics, style, background, clip, cuts,
                            image, video_format, texts, source_video=source if background == "video" else None)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except subprocess.CalledProcessError:  # o ffmpeg abriu o arquivo e não conseguiu ler
        raise HTTPException(400, "não consegui ler este vídeo: exporte de novo como MP4 e envie outra vez")
    except (RuntimeError, subprocess.SubprocessError) as error:  # ffmpeg ausente, com falha ou travado
        raise HTTPException(500, f"não consegui preparar o vídeo: {type(error).__name__}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)  # o job já tem a própria cópia
