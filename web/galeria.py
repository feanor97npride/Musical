# Galeria dos vídeos prontos: os MP4 mais recentes de output/, com ver, baixar e apagar a pasta da música.
import json
import re
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from engine.pipeline import OUTPUT
from web.jobs import JobQueue

LIMIT = 50  # shortcut: lista fixa dos 50 mais recentes, sem paginação; subir se a galeria precisar de mais
NOT_MUSIC = {"historico", "voz"}  # pastas de histórico e de cache da voz em output/, não são músicas
VIDEO = re.compile(r"video-[\w.-]+\.mp4")  # nome gerado pela pipeline: só letras, números, ponto e traço


def _folder(slug: str) -> Path:
    """Pasta de uma música em output/. Nome com barra ou ponto no começo não sai de output/."""
    if slug in NOT_MUSIC or "/" in slug or "\\" in slug or slug.startswith("."):
        raise HTTPException(404, "música não encontrada")
    if not (OUTPUT / slug / "song.json").is_file():
        raise HTTPException(404, "música não encontrada")
    return OUTPUT / slug


def _video(slug: str, name: str) -> Path:
    video = _folder(slug) / name if VIDEO.fullmatch(name) else None
    if video is None or not video.is_file():
        raise HTTPException(404, "vídeo não encontrado")
    return video


def _cover(slug: str, name: str) -> Path:
    """Capa de postar: para-postar/<música>-<variante>.jpg, o mesmo nome que engine/cover.py grava."""
    variant = name.removeprefix("video-").removesuffix(".mp4")
    return OUTPUT / slug / "para-postar" / f"{slug.rsplit('-', 1)[0]}-{variant}.jpg"  # slug = nome-limpo-hash


def _title(slug: str, name: str) -> str:
    props = OUTPUT / slug / f"props-{name.removeprefix('video-').removesuffix('.mp4')}.json"
    try:
        return json.loads(props.read_text(encoding="utf-8")).get("title") or slug
    except (OSError, ValueError):  # sem props (ou corrompido): mostra o nome da pasta
        return slug


def _entry(mtime: float, slug: str, name: str) -> dict:
    video = OUTPUT / slug / name
    return {"slug": slug, "name": name, "title": _title(slug, name),
            "created_at": datetime.fromtimestamp(mtime).isoformat(timespec="seconds"),
            "size_mb": round(video.stat().st_size / (1024 * 1024), 1), "cover": _cover(slug, name).is_file()}


def list_videos() -> list[dict]:
    found = [(video.stat().st_mtime, folder.name, video.name)
             for folder in OUTPUT.glob("*") if folder.is_dir() and folder.name not in NOT_MUSIC and (folder / "song.json").is_file()
             for video in folder.glob("video-*.mp4")]
    return [_entry(*item) for item in sorted(found, reverse=True)[:LIMIT]]


def build_router(queue: JobQueue, check_token: Callable) -> APIRouter:
    router = APIRouter()

    @router.get("/galeria", dependencies=[Depends(check_token)])
    def gallery() -> list[dict]:
        return list_videos()

    @router.get("/galeria/{slug}/{name}/video", dependencies=[Depends(check_token)])
    def gallery_video(slug: str, name: str) -> FileResponse:
        return FileResponse(_video(slug, name), media_type="video/mp4")

    @router.get("/galeria/{slug}/{name}/capa", dependencies=[Depends(check_token)])
    def gallery_cover(slug: str, name: str) -> FileResponse:
        _video(slug, name)  # confere o vídeo antes de procurar a capa
        if not _cover(slug, name).is_file():
            raise HTTPException(404, "capa não encontrada")
        return FileResponse(_cover(slug, name), media_type="image/jpeg")

    @router.delete("/galeria/{slug}", dependencies=[Depends(check_token)], status_code=204)
    def gallery_delete(slug: str) -> None:
        folder = _folder(slug)
        busy = any(job.video is not None and job.video.parent == folder and job.status not in ("done", "error")
                   for job in queue.jobs.values())
        if busy:  # a pipeline ainda escreve nessa pasta: apagar agora deixaria o job sem arquivos
            raise HTTPException(409, "esta música ainda está sendo gerada")
        try:
            shutil.rmtree(folder)
        except OSError:  # no Windows, um vídeo aberto não pode ser apagado
            raise HTTPException(409, "não consegui apagar tudo: feche o vídeo (ou o programa que o usa) e tente de novo")

    return router
