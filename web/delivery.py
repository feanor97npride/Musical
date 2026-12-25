# Entrega para a pasta de saída do Drive (sincronizada no PC): uma subpasta por música, com os MP4 e o postar.txt.
import logging
import os
import shutil
import threading
from pathlib import Path

from engine import mix, publish
from engine.export import exported_path
from engine.posting import parts_text
from web import youtube_auto
from web.jobs import Job
from web.pacote import part_names, song_of

logger = logging.getLogger(__name__)


def queue_youtube(job: Job) -> None:
    """Põe os vídeos na fila do YouTube e, com YOUTUBE_AUTO=1, já envia. Falha aqui não atrapalha o resto."""
    inbox = os.environ.get("DRIVE_INPUT_DIR", "").strip()
    thumbnail = Path(inbox) / job.library_name / "miniatura.jpg" if inbox else None
    try:
        warning = publish.add(job.library_name, [exported_path(video, job.audio) for video in job.ready_videos],
                              job.format == "vertical", job.lyrics.read_text(encoding="utf-8"), thumbnail)
        if warning:
            logger.warning(warning)
            job.add_warning(warning)
        if publish.auto_enabled():
            problem = youtube_auto.send()
            if problem:
                job.add_warning(f"aviso: {problem}")
    except Exception:
        logger.exception("não consegui pôr na fila do YouTube")
        job.add_warning("aviso: não consegui pôr na fila do YouTube; veja a janela do iniciador")


def make_mix(slug: str) -> None:
    """Com MIX_AUTO, monta o mix e o envia. Roda à parte: converter vídeos antigos demora."""
    try:
        if mix.auto(slug) and publish.auto_enabled():
            youtube_auto.send()
    except Exception:
        logger.exception("não consegui montar o mix; rode mix.bat para tentar de novo")


def deliver(job: Job, root: Path) -> Path:
    names = part_names(job)
    dest = root / job.library_name
    dest.mkdir(parents=True, exist_ok=True)
    for video, name in zip(job.ready_videos, names):
        copy = exported_path(video, job.audio)
        shutil.copyfile(copy, dest / name)
        if copy.with_suffix(".jpg").exists():  # capa junto da parte, com o mesmo nome
            shutil.copyfile(copy.with_suffix(".jpg"), dest / Path(name).with_suffix(".jpg").name)
    # o atalho full entrega os dois formatos na mesma pasta: o 16:9 não pode sobrescrever o texto do 9:16
    text_name = "postar-16x9.txt" if job.format == "horizontal" else "postar.txt"
    (dest / text_name).write_text(parts_text(names, song_of(job), job.draft), encoding="utf-8-sig")
    return dest


def deliver_ready(job: Job) -> None:
    """Chamado pela fila quando um job termina bem. Só músicas da pasta do Drive, e só com DRIVE_OUTPUT_DIR preenchido."""
    if job.library_name:
        queue_youtube(job)
    root = os.environ.get("DRIVE_OUTPUT_DIR", "").strip()
    try:
        if job.library_name and root:
            if not Path(root).is_dir():  # sem a checagem, mkdir criaria a árvore dentro de um Drive desligado
                raise OSError(f"pasta de saída do Drive não encontrada: {root}")
            deliver(job, Path(root))
    finally:  # depois da entrega, para o mix não atrasar a música que acabou de ficar pronta
        if job.library_name and job.format == "horizontal":
            slug = job.ready_videos[0].parent.name.rsplit("-", 1)[0]
            threading.Thread(target=make_mix, args=(slug,), daemon=True).start()
