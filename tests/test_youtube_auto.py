# Envio automático que falha: o dono é avisado uma vez no Telegram e o servidor tenta de novo sozinho.
import pytest

from engine import publish
from tests.test_delivery import job_pronto
from web import automacao, delivery, telegram, youtube_auto
from web.jobs import JobQueue


@pytest.fixture
def told(monkeypatch):
    messages: list[str] = []
    monkeypatch.setattr(telegram, "send", lambda text: messages.append(text) or True)
    return messages


def fail(error):
    def publish_pending(**kwargs):
        raise error

    return publish_pending


def test_avisa_uma_vez_por_falha_e_de_novo_depois_de_funcionar(told, monkeypatch):
    monkeypatch.setattr(publish, "publish_pending", fail(RuntimeError("invalid_grant")))
    assert "--login" in youtube_auto.send() and youtube_auto.send()
    assert len(told) == 1
    monkeypatch.setattr(publish, "publish_pending", lambda **kwargs: 0)
    assert youtube_auto.send() is None
    monkeypatch.setattr(publish, "publish_pending", fail(RuntimeError("invalid_grant")))
    youtube_auto.send()
    assert len(told) == 2


def test_envio_em_andamento_nao_e_falha(told, monkeypatch):
    monkeypatch.setattr(publish, "publish_pending", fail(publish.Busy()))
    assert youtube_auto.send() is None and told == []


def test_servidor_liga_a_nova_tentativa_so_com_youtube_auto(monkeypatch):
    started = []

    class Thread:
        def __init__(self, target, args=(), daemon=True):
            self.target = target

        def start(self):
            started.append(self.target)

    monkeypatch.setattr(automacao.threading, "Thread", Thread)
    monkeypatch.delenv("YOUTUBE_AUTO", raising=False)
    automacao.start_automation(JobQueue())
    assert youtube_auto.watch not in started
    monkeypatch.setenv("YOUTUBE_AUTO", "1")
    automacao.start_automation(JobQueue())
    assert youtube_auto.watch in started


def test_video_pronto_leva_o_aviso_de_que_nao_subiu(tmp_path, told, monkeypatch):
    monkeypatch.setenv("YOUTUBE_AUTO", "1")
    monkeypatch.setattr(publish, "publish_pending", fail(RuntimeError("invalid_grant")))
    job = job_pronto(tmp_path)
    job.lyrics.parent.mkdir(exist_ok=True)
    job.lyrics.write_text("verso", encoding="utf-8")
    delivery.queue_youtube(job)
    assert "publicar.bat --login" in job.message and len(told) == 1
