# Os testes nunca ligam as automações do servidor, mesmo que o .env do PC as tenha ligado.
import pytest


@pytest.fixture(autouse=True)
def sem_automacoes(monkeypatch):
    for name in ("DRIVE_AUTO", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_NOTIFY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def youtube_isolado(tmp_path, monkeypatch):
    """Nenhum teste grava na fila real do YouTube nem envia nada de verdade."""
    monkeypatch.setattr("engine.publish.QUEUE", tmp_path / "youtube-fila.json")
    monkeypatch.delenv("YOUTUBE_AUTO", raising=False)
    monkeypatch.setattr("engine.mix.OUTPUT", tmp_path / "saida")
    monkeypatch.setattr("engine.mix.MIX_DIR", tmp_path / "saida" / "mix")
    monkeypatch.delenv("MIX_AUTO", raising=False)
