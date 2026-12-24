import os
import subprocess

import pytest

from engine import mix, publish, youtube_text


def video(slug: str, age: int, name: str = "", source: bool = True) -> None:
    folder = mix.OUTPUT / f"{slug}-abcd1234" / "para-postar"
    folder.mkdir(parents=True)
    target = folder / f"{name or slug}-karaoke-image-16x9.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=2",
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
    assert mix.duration(target) == pytest.approx(6, abs=0.3)
    (item,) = publish.load()
    assert item["mix"] == {"titles": ["Eu Creio, Senhor", "Canta, Minha Alma", "Túmulo Vazio"], "starts": [0, 2, 4]}
    assert mix.used() == {"tumulo-vazio", "canta-minha-alma", "eu-creio-senhor"}


def test_video_fora_do_drive_nao_entra(drive):
    video("teste-do-site", 9)
    assert [slug for slug, _ in mix.songs()] == ["eu-creio-senhor", "canta-minha-alma", "tumulo-vazio"]


def test_automatico_so_com_musicas_novas_suficientes(drive, monkeypatch):
    assert mix.auto() is None  # desligado
    monkeypatch.setenv("MIX_AUTO", "4")
    assert mix.auto() is None  # só há três
    monkeypatch.setenv("MIX_AUTO", "3")
    assert mix.auto() is not None
    assert mix.auto() is None  # as três já entraram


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
