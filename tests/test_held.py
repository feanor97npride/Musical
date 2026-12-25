# Última palavra jogada para depois do solo: volta para junto da penúltima só quando o volume da voz mostra isso.
import json

import numpy as np

from engine import held


def levels(*spans: tuple[float, float]) -> np.ndarray:
    """Volume de 30 s: voz (-20 dB) nos trechos dados e silêncio (-60 dB) no resto."""
    db = np.full(300, -60.0)
    for start, end in spans:
        db[int(start * 10):int(end * 10)] = -20.0
    return db


def song(last_start: float) -> dict:
    words = [{"text": "meu", "start": 1.0, "end": 3.0}, {"text": "lar", "start": last_start, "end": last_start + 1}]
    line = {"id": 0, "text": "meu lar", "section": "verse", "start": 1.0, "end": last_start + 1, "words": words}
    return {"version": 1, "language": "pt", "audio": {"file": "a.mp3", "duration": 60.0, "bpm": 90}, "lines": [line]}


def test_ultima_palavra_volta_e_o_verso_sai_quando_a_voz_para():
    data = song(20.0)
    assert held.fix_lines(data["lines"], lambda: levels((1, 8))) == ["meu lar"]
    line = data["lines"][0]
    assert (line["words"][1]["start"], line["words"][1]["end"], line["end"]) == (3.0, 8.0, 8.0)
    assert held.fix_lines(data["lines"], lambda: levels((1, 8))) == []  # rodar de novo não muda nada


def test_palavra_cantada_depois_de_uma_pausa_fica_onde_esta():
    data = song(20.0)
    assert held.fix_lines(data["lines"], lambda: levels((1, 3), (20, 21))) == []  # calou logo depois da penúltima
    assert held.fix_lines(data["lines"], lambda: levels((1, 22))) == []  # a voz não parou
    # nota anterior segurada, pausa e só então a última palavra, com voz onde o alinhador a pôs
    assert held.fix_lines(data["lines"], lambda: levels((1, 4.5), (20, 21))) == []
    assert data["lines"][0]["words"][1]["start"] == 20.0


def test_sem_verso_suspeito_o_audio_nem_e_lido():
    def fail() -> np.ndarray:
        raise AssertionError("não deveria ler o áudio")

    assert held.fix_lines(song(4.0)["lines"], fail) == []


def test_song_json_em_cache_e_corrigido_e_o_aviso_some(tmp_path, monkeypatch):
    path, voice, warning = tmp_path / "song.json", tmp_path / "vocals.wav", tmp_path / "aviso-sincronia.txt"
    path.write_text(json.dumps(song(20.0)), encoding="utf-8")
    voice.write_bytes(b"x")
    warning.write_text('aviso: o verso "meu lar" ficou na tela por 20 s', encoding="utf-8")
    monkeypatch.setattr(held, "loudness", lambda audio: levels((1, 8)))
    assert "1 verso" in held.repair(path, voice)
    assert json.loads(path.read_text(encoding="utf-8"))["lines"][0]["end"] == 8.0
    assert not warning.exists()
    assert held.repair(path, voice) is None and held.repair(path, tmp_path / "nao-existe.wav") is None


def test_aviso_passa_para_o_proximo_verso_esticado(tmp_path, monkeypatch):
    path, voice, warning = tmp_path / "song.json", tmp_path / "vocals.wav", tmp_path / "aviso-sincronia.txt"
    data = song(20.0)
    data["lines"].append({"id": 1, "section": "verse", "text": "outro verso", "start": 22.0, "end": 45.0,
                          "words": [{"text": "outro", "start": 22.0, "end": 44.0}, {"text": "verso", "start": 44.0, "end": 45.0}]})
    path.write_text(json.dumps(data), encoding="utf-8")
    voice.write_bytes(b"x")
    warning.write_text('aviso: o verso "meu lar" ficou na tela por 20 s', encoding="utf-8")
    monkeypatch.setattr(held, "loudness", lambda audio: levels((1, 8)))
    held.repair(path, voice)
    assert '"outro verso"' in warning.read_text(encoding="utf-8")
