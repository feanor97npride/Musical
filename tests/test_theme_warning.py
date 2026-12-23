# Aviso de tema padrão por falha da API: sai na pipeline e fica na mensagem do job da web. Sem chamada real.
import json
from pathlib import Path

import pytest

from engine import theme
from engine.sync_check import PREFIX as SYNC_PREFIX
from web.job import Job


def song_file(folder: Path) -> Path:
    path = folder / "song.json"
    song = {"version": 1, "language": "pt", "audio": {"file": "a.mp3", "duration": 2.0, "bpm": 100},
            "lines": [{"id": 0, "text": "oi", "section": "verse", "start": 0.0, "end": 1.0,
                       "words": [{"text": "oi", "start": 0.0, "end": 1.0}]}], "theme": None}
    path.write_text(json.dumps(song), encoding="utf-8")
    return path


@pytest.mark.parametrize("has_key", [True, False])
def test_avisa_so_quando_ha_chave_e_a_api_falhou(tmp_path, monkeypatch, capsys, has_key):
    monkeypatch.setattr(theme, "has_api_key", lambda: has_key)
    monkeypatch.setattr(theme, "analyze_theme", lambda _text: theme.default_theme())
    note = theme.apply_to_song(song_file(tmp_path), force=False)
    theme.show_warning(tmp_path / "song.json", skipped=False)
    assert (theme.FAILED_WARNING in capsys.readouterr().out) is has_key
    assert note.startswith("tema padrão")


def test_tema_bom_ou_desligado_nao_avisa(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(theme, "has_api_key", lambda: True)
    path = song_file(tmp_path)
    theme.show_warning(path, skipped=True)
    assert capsys.readouterr().out == ""


def test_job_guarda_o_aviso_do_tema_junto_com_o_de_sincronia(tmp_path):
    job = Job("id", tmp_path, tmp_path / "a.mp3", "karaoke", "gradient", None)
    job.read_line(SYNC_PREFIX + ": x")
    job.read_line(theme.FAILED_WARNING)
    assert job.warning == f"{SYNC_PREFIX}: x\n{theme.FAILED_WARNING}"
