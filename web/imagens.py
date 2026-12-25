# Imagem 9:16 do preset Full: guardada na pasta do job e usada no segundo formato (/variante).
from pathlib import Path

from web.jobs import Job


def add_tiktok_image(job: Job, data: bytes, filename: str) -> None:
    job.background_image_tiktok = job.folder / f"fundo-tiktok{Path(filename).suffix.lower()}"
    job.background_image_tiktok.write_bytes(data)
