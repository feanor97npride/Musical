# Envio ao YouTube com problemas: horário vencido, dois programas ao mesmo tempo, miniatura e recusa. Nada é enviado.
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from engine import publish, youtube

ROOT = Path(__file__).resolve().parents[1]
PAST = "2026-01-01T13:00:00Z"


def add(tmp_path, song, short=False, thumbnail=None):
    video = tmp_path / f"{song}.mp4"
    video.write_bytes(b"0123456789")
    publish.add(song, [video], short, "letra", thumbnail)
    return video


def interrupted(tmp_path, songs):
    for song in songs:
        add(tmp_path, song)
    items = publish.load()
    for item in items:
        item.update(session=f"https://sessao/{item['song']}", size=10, publish_at=PAST)
    publish.save(items)


def fake_youtube(monkeypatch, answers):
    """Sessões antigas respondem o que `answers` disser; devolve as datas das sessões novas."""
    dates = []

    def post(url, params=None, headers=None, json=None, timeout=None):
        dates.append(json["status"]["publishAt"])
        return httpx.Response(200, headers={"Location": f"https://nova/{len(dates)}"})

    def put(url, headers, content=None, timeout=None):
        return httpx.Response(201, json={"id": "novo"}) if content is not None else answers()

    monkeypatch.setattr(youtube, "access_token", lambda: "t")
    monkeypatch.setattr(youtube.httpx, "post", post)
    monkeypatch.setattr(youtube.httpx, "put", put)
    return dates


@pytest.mark.parametrize("answer", [httpx.Response(404), httpx.Response(410),
                                    httpx.Response(308, headers={"Range": "bytes=0-3"})])
def test_horario_vencido_ganha_vaga_futura_uma_por_video(tmp_path, monkeypatch, answer):
    interrupted(tmp_path, ["A", "B"])
    dates = fake_youtube(monkeypatch, lambda: answer)
    assert publish.publish_pending() == 2
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert len(set(dates)) == 2 and all(date > now for date in dates)


def test_envio_ja_terminado_nao_sobe_de_novo(tmp_path, monkeypatch):
    interrupted(tmp_path, ["A"])
    dates = fake_youtube(monkeypatch, lambda: httpx.Response(200, json={"id": "velho"}))
    publish.publish_pending()
    assert dates == [] and publish.load()[0]["video_id"] == "velho"


OTHER = """
import sys
from pathlib import Path
from engine import publish, youtube
publish.QUEUE = Path(sys.argv[1])
youtube.upload = lambda *args: sys.exit("o segundo programa enviou")
publish.add("B", [Path(sys.argv[2])], False, "", None)
try:
    publish.publish_pending()
except RuntimeError as error:
    print(error)
"""


def test_outro_programa_nao_apaga_nem_repete_o_envio(tmp_path, monkeypatch):
    add(tmp_path, "A")
    other = tmp_path / "B.mp4"
    other.write_bytes(b"b")
    sent = []

    def upload(video, body, session, remember):
        if not sent:  # no meio do primeiro envio, o publicar.bat é aberto
            result = subprocess.run([sys.executable, "-c", OTHER, str(publish.QUEUE), str(other)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, result.stderr
            assert "em andamento" in result.stdout
        sent.append(video.stem)
        remember("https://sessao")
        return video.stem

    monkeypatch.setattr(youtube, "upload", upload)
    assert publish.publish_pending() == 2
    assert sent == ["A", "B"]
    assert [item.get("video_id") for item in publish.load()] == ["A", "B"]


def test_versao_nova_nao_substitui_o_video_que_esta_subindo(tmp_path, monkeypatch):
    add(tmp_path, "A")
    warnings = []

    def upload(video, body, session, remember):
        warnings.append(publish.add("A", [video], False, "outra", None))
        return "id"

    monkeypatch.setattr(youtube, "upload", upload)
    publish.publish_pending()
    assert "já foi enviada" in warnings[0] and [item["video_id"] for item in publish.load()] == ["id"]


def test_miniatura_sem_rede_nao_para_o_lote_e_e_tentada_depois(tmp_path, monkeypatch):
    image = tmp_path / "m.jpg"
    image.write_bytes(b"j")
    add(tmp_path, "A", thumbnail=image)
    add(tmp_path, "B")
    monkeypatch.setattr(youtube, "upload", lambda video, *args: video.stem)
    monkeypatch.setattr(youtube, "set_thumbnail", lambda *a: (_ for _ in ()).throw(httpx.ConnectError("sem rede")))
    assert publish.publish_pending() == 2
    done = []
    monkeypatch.setattr(youtube, "set_thumbnail", lambda video_id, path: done.append(video_id))
    publish.publish_pending()
    publish.publish_pending()
    assert done == ["A"]


def test_video_recusado_nao_segura_os_outros(tmp_path, monkeypatch):
    add(tmp_path, "A")
    add(tmp_path, "B")
    tried, told = [], []

    def upload(video, *args):
        tried.append(video.stem)
        if video.stem == "A":
            raise youtube.YouTubeError(400, '{"reason": "invalidTitle"}')
        return "id"

    monkeypatch.setattr(youtube, "upload", upload)
    assert publish.publish_pending(on_rejected=lambda item, error: told.append(item["song"])) == 1
    publish.publish_pending()  # sozinho não insiste
    publish.publish_pending(retry_rejected=True)  # o publicar.bat tenta de novo
    assert tried == ["A", "B", "A"] and told == ["A"]


@pytest.mark.parametrize("status,text", [(400, '{"error": "invalid_grant"}'), (400, "uploadLimitExceeded"),
                                         (403, "quotaExceeded")])
def test_erro_da_conta_para_tudo(tmp_path, monkeypatch, status, text):
    add(tmp_path, "A")
    add(tmp_path, "B")
    tried = []

    def upload(video, *args):
        tried.append(video.stem)
        raise youtube.YouTubeError(status, text)

    monkeypatch.setattr(youtube, "upload", upload)
    with pytest.raises(RuntimeError):
        publish.publish_pending()
    assert tried == ["A"] and not any(item.get("rejected") or item.get("sending") for item in publish.load())


def test_video_recusado_nao_guarda_a_sessao(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(publish, "QUEUE", tmp_path / "fila.json")
    publish.add("s", [video], False, "", None)

    def recusa(path, body, session, remember):
        remember("https://sessao")
        raise youtube.YouTubeError(400, "mediaBodyRequired")

    monkeypatch.setattr(youtube, "upload", recusa)
    monkeypatch.setattr(youtube.YouTubeError, "rejects_video", lambda self: True)
    publish.publish_pending()
    assert "session" not in publish.load()[0]
    assert publish.add("s", [video], False, "", None) is None
