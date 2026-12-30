# Testes do envio: servidor livre durante o ffmpeg, corte por formato, escolha do fundo e senha antes do corpo.
import asyncio
import subprocess
import threading

import pytest
from fastapi.testclient import TestClient

from engine import image
from web import app as web_app
from web import jobs, limites, video_in
from tests.test_web_video import enviar, esperar, video_bytes

precisa_ffmpeg = pytest.mark.skipif(video_in.shutil.which("ffmpeg") is None, reason="precisa do ffmpeg")
PNG = ("fundo.png", b"\x89PNG-falso", "image/png")


def pipeline_falsa(job):
    job.video.parent.mkdir(parents=True, exist_ok=True)
    job.video.write_bytes(b"mp4")
    return 0


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "UPLOADS", tmp_path / "uploads")
    monkeypatch.setattr(video_in, "UPLOADS", tmp_path / "uploads")
    monkeypatch.setattr(jobs, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(jobs, "run_pipeline", pipeline_falsa)
    monkeypatch.setattr(web_app, "ACCESS_TOKEN", "")
    with TestClient(web_app.app) as test_client:
        yield test_client


def tamanho(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0:s=x", str(path)], capture_output=True, text=True, check=True)
    return out.stdout.strip()


@precisa_ffmpeg
def test_servidor_responde_enquanto_o_som_do_mp4_e_extraido(client, tmp_path, monkeypatch):
    comecou, liberar, soltou = threading.Event(), threading.Event(), []
    original = video_in.extract_audio

    def extracao_lenta(video, mp3):
        comecou.set()
        soltou.append(liberar.wait(5))  # False = ninguém conseguiu responder enquanto isso: o laço travou
        original(video, mp3)

    monkeypatch.setattr(video_in, "extract_audio", extracao_lenta)
    data = video_bytes(tmp_path)
    envio = threading.Thread(target=enviar, args=(client, data))
    envio.start()
    assert comecou.wait(10)
    assert client.get("/").status_code == 200
    liberar.set()
    envio.join(30)
    assert soltou == [True]


@precisa_ffmpeg
def test_corte_do_video_roda_na_fila_e_nao_prende_o_envio(client, tmp_path, monkeypatch):
    liberar = threading.Event()
    original = image.crop_video

    def corte_lento(*args, **kwargs):
        assert liberar.wait(10)
        original(*args, **kwargs)

    monkeypatch.setattr(image, "crop_video", corte_lento)
    job_id = enviar(client, video_bytes(tmp_path)).json()["id"]  # responde com o corte ainda parado
    assert client.get(f"/jobs/{job_id}").json()["status"] != "done"
    liberar.set()
    assert esperar(client, job_id)["status"] == "done"


def test_fila_cheia_recusa_o_mp4_antes_do_ffmpeg(client, monkeypatch):
    monkeypatch.setattr(jobs, "MAX_PENDING", 0)
    monkeypatch.setattr(video_in, "has_audio", lambda video: pytest.fail("o ffmpeg não podia rodar"))
    assert enviar(client, b"video").status_code == 429


@precisa_ffmpeg
def test_cada_formato_do_full_tem_o_seu_corte(client, tmp_path):
    primeiro = enviar(client, video_bytes(tmp_path), format="horizontal").json()["id"]
    assert esperar(client, primeiro, 60)["status"] == "done"
    segundo = client.post(f"/jobs/{primeiro}/variante", data={"format": "vertical"}).json()["id"]
    assert esperar(client, segundo, 60)["status"] == "done"
    terceiro = client.post(f"/jobs/{segundo}/variante", data={"format": "horizontal"}).json()["id"]
    assert esperar(client, terceiro, 60)["status"] == "done"  # cópia de uma cópia ainda tem o original
    tamanhos = [tamanho(web_app.queue.jobs[i].background_image) for i in (primeiro, segundo, terceiro)]
    assert tamanhos == ["1920x1080", "1080x1920", "1920x1080"]


@precisa_ffmpeg
@pytest.mark.parametrize("fundo", ["image", "solid"])
def test_mp4_respeita_o_fundo_escolhido(client, tmp_path, fundo):
    files = {"audio": ("m.mp4", video_bytes(tmp_path), "video/mp4")}
    if fundo == "image":
        files["background_image"] = PNG
    resposta = client.post("/jobs", files=files, data={"lyrics": "um", "confirm": "true", "background": fundo})
    assert resposta.status_code == 200
    job = web_app.queue.jobs[resposta.json()["id"]]
    assert job.background == fundo
    assert job.source_video is None
    assert (job.background_image.suffix == ".png") if fundo == "image" else job.background_image is None


def test_mp3_com_fundo_video_e_recusado_no_envio(client):
    resposta = enviar(client, b"ID3fake", nome="musica.mp3")
    assert resposta.status_code == 400
    assert "MP4" in resposta.json()["detail"]


def test_biblioteca_recusa_fundo_video(client, tmp_path, monkeypatch):
    folder = tmp_path / "entrada" / "A"
    folder.mkdir(parents=True)
    (folder / "a.mp3").write_bytes(b"ID3fake")
    (folder / "a.txt").write_text("um", encoding="utf-8")
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(folder.parent))
    resposta = client.post("/biblioteca/A/jobs", data={"confirm": "true", "background": "video"})
    assert resposta.status_code == 400


def chamar_sem_tamanho(token: bytes | None, pedacos: int):
    """POST chunked (sem Content-Length) direto no ASGI: devolve o status e quantos pedaços do corpo foram lidos."""
    lidos, enviados = [], []

    async def receive():
        lidos.append(1)
        corpo = b'--x\r\nContent-Disposition: form-data; name="audio"; filename="a.mp3"\r\n\r\n' if len(lidos) == 1 else b"a" * 1000
        return {"type": "http.request", "body": corpo, "more_body": len(lidos) < pedacos}

    async def send(message):
        enviados.append(message)

    headers = [(b"content-type", b"multipart/form-data; boundary=x")] + ([(b"x-access-token", token)] if token else [])
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": "/letra", "raw_path": b"/letra", "query_string": b"", "root_path": "", "headers": headers,
             "client": ("t", 1), "server": ("t", 80)}
    asyncio.run(web_app.app(scope, receive, send))
    return enviados[0]["status"], len(lidos)


@pytest.mark.parametrize("token", [None, b"errada"])
def test_sem_senha_o_corpo_nem_e_lido(monkeypatch, token):
    monkeypatch.setattr(web_app, "ACCESS_TOKEN", "senha-certa")
    assert chamar_sem_tamanho(token, 50) == (401, 0)


def test_envio_sem_content_length_para_no_limite(monkeypatch):
    monkeypatch.setattr(web_app, "ACCESS_TOKEN", "")
    monkeypatch.setattr(limites, "MAX_REQUEST", 5000)
    status, lidos = chamar_sem_tamanho(None, 50)
    assert status == 413
    assert lidos < 10
