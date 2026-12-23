# Itens de prioridade baixa: marcadores de refrão, deslocamento da legenda, cancelamento na fila e senha curta.
import json
import subprocess

from fastapi import HTTPException

from engine.lyrics import parse_lyrics, unknown_markers
from engine.props import build_props
from web import video_in
from web.jobs import MAX_PENDING, JobQueue


def test_variacoes_de_refrao_e_marcadores():
    for marker in ("[Refrão Final]", "[Refrão 2x]", "[Último Refrão]", "[Refrão]:", "Refrão:", "[Coro (x2)]"):
        assert parse_lyrics(f"{marker}\nvem") == [{"text": "vem", "section": "chorus"}], marker
    assert parse_lyrics("[Pré-Refrão]\nvem")[0]["section"] == "verse"
    assert parse_lyrics("Ele me disse assim:\nvem")[0]["text"] == "Ele me disse assim:"  # verso não vira marcador
    assert unknown_markers("[Solo]\n[Refrão Final]") == ["Solo"]


def test_offset_desloca_a_legenda_sem_sair_da_musica(tmp_path):
    word = {"text": "a", "start": 0.2, "end": 9.8}
    song = {"version": 1, "language": "pt", "audio": {"file": "a.mp3", "duration": 10.0, "bpm": 90},
            "lines": [{"id": 0, "text": "a", "section": "verse", "start": 0.2, "end": 9.8, "words": [word]}]}
    path, audio = tmp_path / "song.json", tmp_path / "a.mp3"
    path.write_text(json.dumps(song), encoding="utf-8")
    audio.write_bytes(b"x")
    late = build_props(path, audio, public_audio=tmp_path / "public", offset=0.5)["song"]["lines"][0]
    assert (late["start"], late["end"], late["words"][0]["start"]) == (0.7, 10.0, 0.7)
    early = build_props(path, audio, public_audio=tmp_path / "public", offset=-0.5)["song"]["lines"][0]
    assert (early["start"], early["end"]) == (0.0, 9.3)


def test_cancelar_na_fila_libera_a_vaga(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from web import app as web_app
    from web import jobs

    monkeypatch.setattr(jobs, "UPLOADS", tmp_path)
    queue = web_app.queue
    queue.jobs.clear()
    created = [queue.create(f"{i}.mp3", b"x", "verso", "karaoke", "gradient", None) for i in range(MAX_PENDING)]
    response = TestClient(web_app.app).post(f"/jobs/{created[0].id}/cancelar",
                                            headers={"X-Access-Token": web_app.ACCESS_TOKEN})
    assert response.status_code == 200
    assert created[0].status == "error" and created[0].finished
    queue.check_room()  # havia 5 na fila: com um cancelado, cabe mais um
    queue.jobs.clear()
    while not queue._pending.empty():
        queue._pending.get()


def test_video_ilegivel_vira_erro_claro(monkeypatch, tmp_path):
    def broken(*args):
        raise subprocess.CalledProcessError(1, "ffmpeg")

    monkeypatch.setattr(video_in, "has_audio", lambda video: True)
    monkeypatch.setattr(video_in, "extract_audio", broken)
    monkeypatch.setattr(video_in, "UPLOADS", tmp_path)
    try:
        video_in.create_from_video(JobQueue(), b"x", "a.mp4", "verso", "karaoke", "gradient", None, None, "vertical", None, None)
    except HTTPException as error:
        assert error.status_code == 400
    else:
        raise AssertionError("deveria recusar")
    assert not list(tmp_path.iterdir())


def test_marcador_nao_engole_verso_nem_adivinha_secao():
    assert [line["text"] for line in parse_lyrics("a\nPonte (que me leva até você):\nb")][1] == "Ponte (que me leva até você):"
    assert unknown_markers("[Antes do Refrão]\n[Solo antes do refrão]") == ["Antes do Refrão", "Solo antes do refrão"]
    assert parse_lyrics("[Refrão (suave)]\nvem")[0]["section"] == "chorus"


def test_cortes_usam_os_tempos_deslocados(tmp_path):
    import argparse

    from engine import pipeline

    lines = [{"id": i, "text": "a", "section": "verse", "start": s, "end": e, "words": [{"text": "a", "start": s, "end": e}]}
             for i, (s, e) in enumerate([(1, 4), (20, 29), (29.2, 33), (50, 55)])]
    song = tmp_path / "song.json"
    song.write_text(json.dumps({"audio": {"duration": 60.0}, "lines": lines}), encoding="utf-8")
    job = pipeline.Job(argparse.Namespace(cuts=30.0, offset=1.5, clip=None), tmp_path / "a.txt", tmp_path)
    clips = [item.args.clip for item in pipeline._cut_jobs(job)]
    for start, end in [(s + 1.5, e + 1.5) for s, e in [(1, 4), (20, 29), (29.2, 33), (50, 55)]]:
        assert any(a <= start and end <= b for a, b in clips), (start, end, clips)
