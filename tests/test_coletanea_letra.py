import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from engine import coletanea_legenda, coletanea_letra, mix_video


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def song(duration: float, *verses: tuple[float, float, str]) -> dict:
    lines = [{"id": index, "text": text, "section": "verse", "start": start, "end": end,
              "words": [{"text": text, "start": start, "end": end}]} for index, (start, end, text) in enumerate(verses)]
    return {"version": 1, "language": "pt", "audio": {"file": "a.mp3", "duration": duration, "bpm": 90.0},
            "lines": lines, "theme": None}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(coletanea_letra, "OUTPUT", tmp_path / "output")
    for name in ("musicas", "pronto", "output/meu-refugio-0a1b2c3d", "output/meu-refugio-ffffffff"):
        (tmp_path / name).mkdir(parents=True)
    for name, extra in (("Meu_Refúgio", ()), ("Zelo", ("-metadata", "lyrics-eng=[Intro] (piano)\n[Verse]\nZelo santo (Fade out)"))):
        ffmpeg("-f", "lavfi", "-i", "sine=d=30", *extra, tmp_path / "musicas" / f"{name}.mp3")
    ffmpeg("-f", "lavfi", "-i", "color=black:s=640x360:r=25:d=57", "-f", "lavfi", "-i", "sine=d=57", "-pix_fmt", "yuv420p",
           tmp_path / "pronto" / "coletanea-1.mp4")
    (tmp_path / "pronto" / "coletanea-1.txt").write_text("0:00 Meu Refúgio\n0:27 Zelo\n", encoding="utf-8")
    (tmp_path / "output/meu-refugio-0a1b2c3d/song.json").write_text(json.dumps(song(30.2, (5, 10, "Tu és meu refúgio"))))
    (tmp_path / "output/meu-refugio-ffffffff/song.json").write_text(json.dumps(song(99, (5, 10, "Outra gravação"))))
    return tmp_path


def fake_align(monkeypatch, texts: list[str]) -> None:
    def align(audio, text, model_name):
        texts.append(text)
        return SimpleNamespace(warning=None, to_dict=lambda: song(30, (10, 15, "Zelo santo")))
    monkeypatch.setitem(sys.modules, "engine.align", SimpleNamespace(align=align))
    monkeypatch.setattr("engine.align", sys.modules["engine.align"], raising=False)


def brightest(video, second: float) -> int:
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(second), "-i", video, "-frames:v", "1", "-f", "rawvideo",
                           "-pix_fmt", "gray", "-"], capture_output=True, check=True)
    return max(done.stdout)


def test_grava_a_letra_na_hora_certa(folder, monkeypatch, capsys):
    texts = []
    fake_align(monkeypatch, texts)
    assert coletanea_letra.main(["--pasta", str(folder)]) == 0, capsys.readouterr().out
    target = folder / "pronto" / "coletanea-1-letra.mp4"
    assert mix_video.probe(target).duration == pytest.approx(57, abs=0.2)
    assert texts == ["[Intro]\n[Verse]\nZelo santo\n"]  # a letra veio de dentro do MP3
    assert [brightest(target, second) > 150 for second in (3, 7, 20, 40, 50)] == [False, True, False, True, False]
    assert coletanea_letra.main(["--pasta", str(folder)]) == 0  # de novo: usa o que já tem e ignora o vídeo com letra
    assert len(texts) == 1 and len(list((folder / "pronto").glob("*.mp4"))) == 2


def test_sem_letra_tira_do_audio_e_pede_revisao(folder, monkeypatch, capsys):
    ffmpeg("-f", "lavfi", "-i", "sine=d=30", folder / "musicas" / "Zelo.mp3")

    def transcribe(argv):
        with open(argv[argv.index("--out") + 1], "w", encoding="utf-8") as text:
            text.write("zelo sando\n")
        return 0
    monkeypatch.setitem(sys.modules, "engine.transcribe", SimpleNamespace(main=transcribe))
    monkeypatch.setattr("engine.transcribe", sys.modules["engine.transcribe"], raising=False)
    assert coletanea_letra.main(["--pasta", str(folder)]) == 0
    assert "Falta você conferir" in capsys.readouterr().out
    assert (folder / "letras" / "Zelo.txt").exists() and not list((folder / "pronto").glob("*-letra.mp4"))


def test_musicas_trocadas_depois_do_video(folder, capsys):
    ffmpeg("-f", "lavfi", "-i", "sine=d=30", folder / "musicas" / "Mais uma.mp3")
    assert coletanea_letra.main(["--pasta", str(folder)]) == 1
    assert "mudaram depois" in capsys.readouterr().out


def test_versos_nao_se_sobrepoem_e_ignora_verso_sem_tempo():
    lines = song(30, (1, 4, "um"), (4, 8, "dois"), (29.9, 29.91, "perdido"))["lines"]
    assert coletanea_legenda.on_timeline(lines, 100, 130) == [(100.7, 103.7, "um"), (103.7, 108.8, "dois")]
    assert "{\\fad(500,400)}a/b c\n" in coletanea_legenda.script([(0, 1, "{a\\b} c,")])
