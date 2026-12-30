import pytest

from engine import gerar_publicar as tool, publish
from web import drive_auto


@pytest.fixture
def pc(tmp_path, monkeypatch):
    inbox = tmp_path / "entrada"
    inbox.mkdir()
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(inbox))
    monkeypatch.setenv("DRIVE_AUTO", "1")
    monkeypatch.setattr(tool, "load_dotenv", lambda path: None)
    monkeypatch.setattr(tool, "server_open", lambda: True)
    monkeypatch.setattr(tool.time, "sleep", lambda seconds: None)
    made = []

    def generate(argv):
        (inbox / "Nova").mkdir()
        (inbox / "Nova" / "musica.mp3").write_bytes(b"mp3")
        made.append(1)
        return 0

    monkeypatch.setattr(tool.generate, "main", generate)
    return made


def test_nao_gasta_com_o_programa_fechado(pc, monkeypatch):
    monkeypatch.setattr(tool, "server_open", lambda: False)
    assert tool.main() == 1 and not pc


def test_nao_gasta_sem_drive_automatico(pc, monkeypatch):
    monkeypatch.delenv("DRIVE_AUTO")
    assert tool.main() == 1 and not pc


def test_espera_os_videos_e_envia(pc, monkeypatch, capsys):
    states = iter([{}, {}, {"Nova": "assinatura"}])
    monkeypatch.setattr(drive_auto, "load_state", lambda: next(states))
    tries = []

    def send():
        tries.append(1)
        if len(tries) == 1:
            raise publish.Busy()
        publish.save([{"key": "Nova/a.mp4", "song": "Nova", "short": False, "video_id": "x"}])

    monkeypatch.setattr(publish, "publish_pending", send)
    assert tool.main() == 0
    assert len(tries) == 2 and "agendado" in capsys.readouterr().out


def test_avisa_quando_o_video_falhou(pc, monkeypatch, capsys):
    monkeypatch.setattr(drive_auto, "load_state", lambda: {"Nova": "assinatura"})
    monkeypatch.setattr(publish, "publish_pending", lambda: 0)
    assert tool.main() == 1
    assert "nem tudo" in capsys.readouterr().out
