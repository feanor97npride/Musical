# Envio ao YouTube: fila, horários, textos e retomada, sem falar com o YouTube.
from datetime import datetime

import httpx
import pytest

from engine import publish, youtube, youtube_text


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "QUEUE", tmp_path / "fila.json")
    monkeypatch.delenv("YOUTUBE_SHORT_HOURS", raising=False)
    monkeypatch.delenv("YOUTUBE_LONG_HOURS", raising=False)
    videos = [tmp_path / f"{n}.mp4" for n in range(4)]
    for video in videos:
        video.write_bytes(b"x" * 10)
    publish.add("Túmulo Vazio", videos[:1], False, "[Verse]\nEle vive\n(Repete)", None)
    publish.add("Túmulo Vazio", videos[1:], True, "Ele vive", None)
    return videos


def test_envia_cada_video_uma_vez_em_horarios_diferentes(queue, monkeypatch):
    bodies = []
    monkeypatch.setattr(youtube, "upload",
                        lambda video, body, session, remember: bodies.append(body) or str(len(bodies)))
    publish.add("Túmulo Vazio", queue[:1], False, "", None)  # repetido: não entra
    assert publish.publish_pending() == 4
    assert publish.publish_pending() == 0
    status = [body["status"] for body in bodies]
    assert len({s["publishAt"] for s in status[1:]}) == 3
    assert all(s["privacyStatus"] == "private" and s["containsSyntheticMedia"] for s in status)
    assert "[Verse]" not in bodies[0]["snippet"]["description"] and "(Repete)" not in bodies[0]["snippet"]["description"]
    assert all(len(body["snippet"]["title"]) <= 100 for body in bodies)


def test_simular_nao_envia_nem_grava(queue, monkeypatch):
    monkeypatch.setattr(youtube, "upload", lambda *args: pytest.fail("não podia enviar"))
    before = publish.QUEUE.read_text(encoding="utf-8")
    assert publish.publish_pending(dry_run=True) == 4
    assert publish.QUEUE.read_text(encoding="utf-8") == before


def test_horario_passado_fica_para_o_proximo(monkeypatch):
    monkeypatch.setenv("YOUTUBE_LONG_HOURS", "10:00")
    now = datetime(2026, 12, 22, 9, 30).astimezone()  # menos de 1 h de folga: vai para amanhã
    slot = datetime.fromisoformat(publish.next_slot(False, set(), now).replace("Z", "+00:00")).astimezone()
    assert (slot.day, slot.hour) == (23, 10)


def test_titulo_longo_cabe_no_limite():
    body = youtube_text.body("A" * 150, True, 0, "", "2026-12-23T13:00:00Z")
    assert len(body["snippet"]["title"]) <= 100


def test_retoma_o_envio_sem_criar_outro_video(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0123456789")
    sent = []

    def put(url, headers, content=None, timeout=None):
        if content is None:
            return httpx.Response(308, headers={"Range": "bytes=0-3"})
        sent.append((headers["Content-Range"], b"".join(content)))
        return httpx.Response(201, json={"id": "abc"})

    monkeypatch.setattr(youtube, "access_token", lambda: "t")
    monkeypatch.setattr(youtube.httpx, "put", put)
    monkeypatch.setattr(youtube.httpx, "post", lambda *a, **k: pytest.fail("não podia abrir outra sessão"))
    assert youtube.upload(video, {}, "https://sessao", lambda s: None) == "abc"
    assert sent == [("bytes 4-9/10", b"456789")]


def test_musica_ja_enviada_nao_volta_para_a_fila(queue, monkeypatch, tmp_path):
    monkeypatch.setattr(youtube, "upload", lambda *args: "id")
    publish.publish_pending()
    novo = tmp_path / "outro-estilo.mp4"
    novo.write_bytes(b"y")
    before = publish.load()
    assert "já foi enviada" in publish.add("Túmulo Vazio", [novo], True, "letra nova", None)
    assert publish.load() == before


def test_versao_nova_substitui_a_que_ainda_nao_foi_enviada(queue, tmp_path):
    novo = tmp_path / "corrigido.mp4"
    novo.write_bytes(b"y")
    assert publish.add("Túmulo Vazio", [novo], True, "letra nova", None) is None
    shorts = [item for item in publish.load() if item["short"]]
    assert [(item["video"], item["lyrics"]) for item in shorts] == [(str(novo), "letra nova")]
    assert len([item for item in publish.load() if not item["short"]]) == 1  # o vídeo completo continua


def test_envio_iniciado_cujo_arquivo_sumiu_nao_trava_a_musica(queue, tmp_path):
    items = publish.load()
    items[0]["session"] = "https://sessao"
    publish.save(items)
    queue[0].unlink()
    novo = tmp_path / "novo.mp4"
    novo.write_bytes(b"y")
    assert publish.add("Túmulo Vazio", [novo], False, "", None) is None
    assert [item["video"] for item in publish.load() if not item["short"]] == [str(novo)]


def test_arquivo_refeito_nao_retoma_a_sessao_antiga(queue, monkeypatch):
    items = publish.load()
    items[0].update(session="https://sessao", size=999, publish_at="2030-01-01T13:00:00Z")
    publish.save(items)
    sessions = []
    monkeypatch.setattr(youtube, "upload", lambda video, body, session, remember: sessions.append(session) or "id")
    publish.publish_pending()
    assert sessions[0] is None
