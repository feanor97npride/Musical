import os
import subprocess

import pytest

from engine import mix, mix_video, publish, youtube_text


def video(slug: str, age: int, name: str = "", fps: int = 25) -> None:
    folder = mix.OUTPUT / f"{slug}-abcd1234" / "para-postar"
    folder.mkdir(parents=True)
    target = folder / f"{name or slug}-karaoke-image-16x9.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=s=320x180:r={fps}:d=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", "-pix_fmt", "yuv420p", str(target)], check=True)
    os.utime(target, (1000 + age, 1000 + age))


@pytest.fixture
def drive(tmp_path, monkeypatch):
    inbox = tmp_path / "entrada"
    for name in ("Túmulo Vazio", "Canta, Minha Alma", "Eu Creio, Senhor"):
        (inbox / name).mkdir(parents=True)
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(inbox))
    video("tumulo-vazio", 1)
    video("canta-minha-alma", 2)
    video("eu-creio-senhor", 3)


def test_mix_junta_marca_e_entra_na_fila(drive):
    target = mix.make(mix.songs())
    assert mix_video.probe(target).duration == pytest.approx(6, abs=0.3)
    (item,) = publish.load()
    assert item["mix"] == {"titles": ["Eu Creio, Senhor", "Canta, Minha Alma", "Túmulo Vazio"], "starts": [0, 2, 4]}
    assert mix.used() == {"tumulo-vazio", "canta-minha-alma", "eu-creio-senhor"}


def test_video_fora_do_drive_nao_entra(drive):
    video("teste-do-site", 9)
    assert [slug for slug, _ in mix.songs()] == ["eu-creio-senhor", "canta-minha-alma", "tumulo-vazio"]


def test_automatico_so_com_musicas_novas_suficientes(drive, monkeypatch):
    assert mix.auto() is None  # desligado
    monkeypatch.setenv("MIX_AUTO", "4")
    assert mix.auto("eu-creio-senhor") is None  # primeira vez: as duas antigas ficam de fora
    monkeypatch.setenv("MIX_AUTO", "3")
    for age, slug in enumerate(("nova-um", "nova-dois"), 10):
        assert mix.auto("eu-creio-senhor") is None
        (mix.OUTPUT.parent / "entrada" / slug).mkdir()
        video(slug, age)
    assert mix.auto("nova-dois") is not None  # eu-creio-senhor + as duas novas
    assert mix.auto("nova-dois") is None
    assert publish.load()[0]["mix"]["titles"] == ["Eu Creio, Senhor", "nova-um", "nova-dois"]


def test_menos_de_tres_nao_faz_mix(capsys):
    assert mix.main([]) == 1
    assert "pelo menos 3" in capsys.readouterr().out


def test_descricao_tem_capitulos():
    body = youtube_text.mix_body(["A", "B", "C"], [0, 200, 3700], 0, "2026-12-26T13:00:00Z")
    assert "0:00 A\n3:20 B\n1:01:40 C" in body["snippet"]["description"]
    assert body["snippet"]["title"].startswith("3 Louvores")


def test_mix_da_fila_e_enviado_com_capitulos(drive, capsys):
    mix.make(mix.songs())
    assert publish.publish_pending(dry_run=True) == 1
    assert "3 Louvores" in capsys.readouterr().out


def test_nao_repete_musicas_sem_pedir(drive, capsys):
    assert mix.main([]) == 0
    assert mix.main([]) == 1
    assert "--repetir" in capsys.readouterr().out
    assert len(publish.load()) == 1
    assert mix.main(["--repetir"]) == 0
    assert len(publish.load()) == 2


def test_drive_fechado_nao_monta_mix(drive, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(tmp_path / "desligado"))
    assert mix.main([]) == 1
    assert "Google Drive" in capsys.readouterr().out and publish.load() == []


def test_video_de_30_quadros_e_convertido(drive):
    (mix.OUTPUT.parent / "entrada" / "antiga").mkdir()
    video("antiga", 9, fps=30)
    info = mix_video.probe(mix.make(mix.songs()))
    assert info.video[3] == "25/1" and info.video[1:3] == (1920, 1080)
    assert info.duration == pytest.approx(8, abs=0.3)


def test_video_estragado_fica_de_fora(drive, capsys):
    (mix.OUTPUT.parent / "entrada" / "vazio").mkdir()
    broken = mix.OUTPUT / "vazio-abcd1234" / "para-postar"
    broken.mkdir(parents=True)
    (broken / "vazio-16x9.mp4").write_bytes(b"")
    assert len(mix.songs()) == 3 and "vazio" in capsys.readouterr().out


def test_mix_json_estragado_avisa_e_nao_enfileira(drive, capsys):
    mix.MIX_DIR.mkdir(parents=True)
    (mix.MIX_DIR / "mix.json").write_text("", encoding="utf-8")
    assert mix.main([]) == 1
    assert "estragado" in capsys.readouterr().out and publish.load() == []


def test_musica_chamada_mix_nao_apaga_o_mix_da_fila(drive, tmp_path):
    mix.make(mix.songs())
    other = tmp_path / "m.mp4"
    other.write_bytes(b"x")
    assert publish.add("Mix", [other], False, "", None) is None
    assert len(publish.load()) == 2


def test_musica_antiga_fora_do_drive_continua_antiga(drive, monkeypatch):
    video("sem-pasta", 4)
    monkeypatch.setenv("MIX_AUTO", "3")
    mix.auto()
    (mix.OUTPUT.parent / "entrada" / "sem-pasta").mkdir()
    assert "sem-pasta" in mix._read("antigas.json")


def test_sem_ffprobe_o_aviso_e_claro(drive, monkeypatch, capsys):
    monkeypatch.setattr("engine.mix_video.shutil.which", lambda name: None)
    assert mix.main([]) == 1
    assert "FFmpeg" in capsys.readouterr().out
