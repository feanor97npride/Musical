# Testes da galeria dos vídeos prontos: lista, capa, vídeo, apagar e os caminhos que não podem sair de output/.
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web import app as web_app
from web import galeria
from web.jobs import Job


def make_music(out: Path, slug: str, variant: str, title: str | None, age: float, cover: bool = False) -> None:
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "song.json").write_text("{}", encoding="utf-8")
    video = folder / f"video-{variant}.mp4"
    video.write_bytes(b"mp4")
    os.utime(video, (age, age))  # mais antigo quanto menor o valor
    if title is not None:
        (folder / f"props-{variant}.json").write_text(json.dumps({"title": title}), encoding="utf-8")
    if cover:
        (folder / "para-postar").mkdir(exist_ok=True)
        (folder / "para-postar" / f"{slug.rsplit('-', 1)[0]}-{variant}.jpg").write_bytes(b"jpg")


@pytest.fixture
def client(tmp_path, monkeypatch):
    out = tmp_path / "output"
    monkeypatch.setattr(galeria, "OUTPUT", out)
    monkeypatch.setattr(web_app, "ACCESS_TOKEN", "")
    make_music(out, "musica-a-11111111", "karaoke-gradient", "Título A", age=100.0, cover=True)  # idade = mtime
    make_music(out, "musica-b-22222222", "karaoke-gradient", None, age=300.0)
    make_music(out, "musica-c-33333333", "karaoke-gradient", "Título C", age=200.0)
    (out / "historico").mkdir()  # não é música
    (out / "sem-musica").mkdir()  # sem song.json: não entra
    (out / "sem-musica" / "video-x.mp4").write_bytes(b"mp4")
    return TestClient(web_app.app)


def test_lista_do_mais_recente_com_titulo_e_capa(client):
    items = client.get("/galeria").json()
    assert [item["slug"] for item in items] == ["musica-b-22222222", "musica-c-33333333", "musica-a-11111111"]  # maior idade = mais recente
    assert items[2]["title"] == "Título A" and items[2]["cover"] is True
    assert items[0]["title"] == "musica-b-22222222" and items[0]["cover"] is False  # sem props, mostra o nome da pasta


def test_lista_tem_no_maximo_cinquenta(client, monkeypatch, tmp_path):
    monkeypatch.setattr(galeria, "LIMIT", 2)
    assert len(client.get("/galeria").json()) == 2


def test_baixa_video_e_capa(client):
    assert client.get("/galeria/musica-a-11111111/video-karaoke-gradient.mp4/video").content == b"mp4"
    assert client.get("/galeria/musica-a-11111111/video-karaoke-gradient.mp4/capa").content == b"jpg"
    assert client.get("/galeria/musica-b-22222222/video-karaoke-gradient.mp4/capa").status_code == 404


@pytest.mark.parametrize("slug, name", [("..", "video-x.mp4"), ("historico", "video-x.mp4"), (".hidden", "video-x.mp4"),
                                        ("musica-a-11111111", "../song.json"), ("musica-a-11111111", "song.json"),
                                        ("musica-a-11111111", "video-x.mp4.exe")])
def test_caminhos_fora_da_galeria_sao_recusados(client, slug, name):
    assert client.get(f"/galeria/{slug}/{name}/video").status_code == 404


def test_apagar_tira_a_pasta_e_da_lista(client, tmp_path):
    assert client.delete("/galeria/musica-b-22222222").status_code == 204
    assert not (tmp_path / "output" / "musica-b-22222222").exists()
    assert "musica-b-22222222" not in [item["slug"] for item in client.get("/galeria").json()]
    assert client.delete("/galeria/musica-b-22222222").status_code == 404


def test_nao_apaga_musica_que_ainda_esta_sendo_gerada(client, tmp_path):
    folder = tmp_path / "output" / "musica-b-22222222"
    job = Job("id", folder, folder / "m.mp3", "karaoke", "gradient", None, video=folder / "video-karaoke-gradient.mp4")
    job.status = "running"
    web_app.queue.jobs["id"] = job
    try:
        assert client.delete("/galeria/musica-b-22222222").status_code == 409
        assert folder.exists()
    finally:
        web_app.queue.jobs.pop("id", None)


def test_galeria_pede_a_senha(client, monkeypatch):
    monkeypatch.setattr(web_app, "ACCESS_TOKEN", "segredo")
    assert client.get("/galeria").status_code == 401
    assert client.delete("/galeria/musica-b-22222222").status_code == 401
    assert client.get("/galeria", headers={"X-Access-Token": "segredo"}).status_code == 200
