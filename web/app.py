# Web mínima com FastAPI: envio de MP3 + letra, progresso por job e download do MP4.
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from engine.pipeline import ROOT
from engine.props import BACKGROUNDS, SUBTITLE_STYLES as STYLES
from engine.write_lyrics import write_lyrics
from web import history
from web.automacao import start_automation
from web.biblioteca import build_router
from web.delivery import deliver_ready
from web.galeria import build_router as galeria_router
from web.historico_rotas import build_router as historico_router
from web.jobs import Job, JobQueue, QueueFull
from web.letra import build_router as letra_router
from web.limites import MAX_BYTES, MAX_IMAGE_BYTES, MAX_VIDEO_BYTES, WRONG_PASSWORD, UploadGuard, read_limited, token_ok
from web.pacote import build_pack, parse_draft
from web.imagens import add_tiktok_image
from web.video_in import create_from_video

load_dotenv(ROOT / ".env")
CUTS = {"": None, "15": 15, "30": 30, "60": 60, "90": 90}  # segundos por corte; vazio = um vídeo só
STATIC = Path(__file__).resolve().parent / "static"
# senha opcional: sem ela, qualquer um que acessa o servidor usa (uso local)
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "").strip()
# sites que podem chamar o servidor de outra origem, ex.: a página no Cloudflare Pages
ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "").split(",") if origin.strip()]
queue = JobQueue()
queue.on_ready = deliver_ready  # músicas da pasta do Drive são copiadas para a pasta de saída ao terminar


@asynccontextmanager
async def lifespan(_app: FastAPI):
    queue.start()
    start_automation(queue)
    yield


app = FastAPI(title="Lyric Video Generator", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)  # sem /docs pelo túnel
app.add_exception_handler(QueueFull, lambda request, error: JSONResponse({"detail": str(error)}, status_code=429))
# antes do CORS na ordem de criação: o CORS fica por fora e o 401/413 também leva o cabeçalho dele
app.add_middleware(UploadGuard, allowed=lambda token: token_ok(token, ACCESS_TOKEN))
CORS_METHODS = ["GET", "POST", "DELETE"]  # DELETE é o apagar do histórico, usado pelo site no Cloudflare Pages
if ALLOWED_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=CORS_METHODS,
                       allow_headers=["X-Access-Token"])


def _check_token(x_access_token: str | None = Header(None)) -> None:
    if not token_ok(x_access_token, ACCESS_TOKEN):
        raise HTTPException(401, WRONG_PASSWORD)


def _clip(start: str, end: str) -> tuple[float, float] | None:
    if not start and not end:
        return None
    try:
        begin, finish = float(start), float(end)
    except ValueError:
        raise HTTPException(400, "início e fim do trecho devem ser números em segundos")
    if not 0 <= begin < finish:
        raise HTTPException(400, "o trecho precisa começar em 0 ou depois e terminar depois do início")
    return begin, finish


def _find(job_id: str) -> Job:
    job = queue.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "job não encontrado")
    return job


def _check_options(style: str, background: str, cuts: str, video_format: str) -> None:
    if style not in STYLES:
        raise HTTPException(400, "estilo de legenda desconhecido")
    if background not in BACKGROUNDS:
        raise HTTPException(400, "fundo desconhecido")
    if cuts not in CUTS:
        raise HTTPException(400, "duração de corte desconhecida")
    if video_format not in ("vertical", "horizontal"):
        raise HTTPException(400, "formato desconhecido")


app.include_router(build_router(queue, _check_token, _check_options, CUTS))
app.include_router(letra_router(queue, _check_token, _find, read_limited))
app.include_router(historico_router(_check_token))
app.include_router(galeria_router(queue, _check_token))


@app.post("/jobs", dependencies=[Depends(_check_token)])
async def create_job(audio: UploadFile = File(...), lyrics: str = Form(""), style: str = Form("karaoke"),
                     background: str = Form("gradient"), clip_start: str = Form(""), clip_end: str = Form(""),
                     cuts: str = Form(""), background_image: UploadFile | None = File(None),
                     background_image_tiktok: UploadFile | None = File(None), video_format: str = Form("vertical", alias="format"),
                     confirm: bool = Form(False),
                     draft: str = Form("")) -> dict:
    if not confirm:
        raise HTTPException(400, "confirme que a música é sua ou que você tem autorização para usá-la")
    try:
        texts = parse_draft(draft)  # textos da letra, para o pacote; vazio = sem eles
    except ValueError as error:
        raise HTTPException(400, f"textos para postar: {error}")
    name = (audio.filename or "").lower()
    if not name.endswith((".mp3", ".mp4")):
        raise HTTPException(400, "envie um arquivo .mp3 ou .mp4")
    if not lyrics.strip():
        raise HTTPException(400, "a letra não pode estar vazia")
    _check_options(style, background, cuts, video_format)
    if background == "video" and not name.endswith(".mp4"):
        raise HTTPException(400, "o fundo Meu vídeo só funciona com um vídeo MP4: escolha outro fundo")
    image = None
    if background == "image":
        suffix = Path(background_image.filename or "").suffix.lower() if background_image else ""
        if suffix not in (".jpg", ".jpeg", ".png"):
            raise HTTPException(400, "envie a imagem de fundo em JPG ou PNG")
        image = (await read_limited(background_image, MAX_IMAGE_BYTES), suffix)
    clip = _clip(clip_start, clip_end)
    if CUTS[cuts] and clip:
        raise HTTPException(400, "use trecho ou cortes, não os dois")
    data = await read_limited(audio, MAX_VIDEO_BYTES if name.endswith(".mp4") else MAX_BYTES)
    queue.check_room()  # fila cheia recusa antes de gastar tempo no ffmpeg
    if name.endswith(".mp4"):  # o ffmpeg roda numa thread: o servidor continua respondendo
        job = await run_in_threadpool(create_from_video, queue, data, audio.filename or "musica.mp4", lyrics, style,
                                      background, clip, CUTS[cuts], video_format, texts, image)
    else:
        job = queue.create(audio.filename or "musica.mp3", data, lyrics, style, background, clip, CUTS[cuts], image, video_format, texts)
    if background == "image" and background_image_tiktok and background_image_tiktok.filename:  # imagem 9:16 do Full
        add_tiktok_image(job, await read_limited(background_image_tiktok, MAX_IMAGE_BYTES), background_image_tiktok.filename)
    return {"id": job.id}


@app.get("/jobs/{job_id}", dependencies=[Depends(_check_token)])
def job_status(job_id: str) -> dict:
    return _find(job_id).to_dict()


@app.post("/jobs/{job_id}/variante", dependencies=[Depends(_check_token)])
def job_variant(job_id: str, video_format: str = Form("vertical", alias="format"), cuts: str = Form("")) -> dict:
    """Outro formato da mesma música, com a letra e o MP3 já enviados (preset full da página)."""
    job = _find(job_id)
    if video_format not in ("vertical", "horizontal"):
        raise HTTPException(400, "formato desconhecido")
    if cuts not in CUTS:
        raise HTTPException(400, "duração de corte desconhecida")
    if job.status != "done" or job.kind != "video":  # só copia música já processada (letra e jobs com erro não têm o MP3 pronto)
        raise HTTPException(409, "só dá para criar outro formato de um vídeo já pronto")
    return {"id": queue.clone(job, video_format, CUTS[cuts]).id}

@app.get("/jobs/{job_id}/video", dependencies=[Depends(_check_token)])
def job_video(job_id: str, n: int | None = None) -> FileResponse:
    job = _find(job_id)
    if job.status != "done" or job.video is None:
        raise HTTPException(409, "o vídeo ainda não está pronto")
    if n is None:
        if len(job.ready_videos) > 1:
            raise HTTPException(400, "este job tem cortes: informe o número do corte em n")
        n = 0
    if not 0 <= n < len(job.ready_videos):  # só os arquivos da lista do job; o cliente não escolhe caminho
        raise HTTPException(404, "corte não encontrado")
    if not Path(job.ready_videos[n]).is_file():
        raise HTTPException(404, "este vídeo foi apagado")
    return FileResponse(job.ready_videos[n], media_type="video/mp4")


@app.get("/jobs/{job_id}/pacote.zip", dependencies=[Depends(_check_token)])
def job_pack(job_id: str) -> FileResponse:
    job = _find(job_id)
    if job.status != "done" or not job.ready_videos:
        raise HTTPException(409, "o vídeo ainda não está pronto")
    try:
        pack = build_pack(job)
    except FileNotFoundError:
        raise HTTPException(404, "os arquivos deste vídeo foram apagados")
    return FileResponse(pack, media_type="application/zip", filename=f"{job.audio.stem}-pacote.zip")


@app.post("/lyrics", dependencies=[Depends(_check_token)])
def create_lyrics(context: str = Form("")) -> dict:
    # def, não async: a chamada à API leva segundos e o FastAPI roda a rota fora do laço do servidor
    try:
        draft = write_lyrics(context)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RuntimeError as error:
        raise HTTPException(503, str(error))
    return history.add(context, draft)  # a letra gerada fica no histórico, para não se perder


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
