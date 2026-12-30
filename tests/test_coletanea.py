import subprocess

import pytest

from engine import coletanea, coletanea_ordem, coletanea_video, mix_video, publish


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(coletanea_video, "SIZE", (320, 180))
    for name in ("musicas", "cenas"):
        (tmp_path / name).mkdir()
    for name, volume in (("10 Ainda Há Luz", 0.9), ("2 - Tua Presença", 0.05), ("1 Teu Redil", 0.3)):
        ffmpeg("-f", "lavfi", "-i", f"sine=d=30,volume={volume}", tmp_path / "musicas" / f"{name}.mp3")
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=5", tmp_path / "cenas" / "1 campo.mp4")
    ffmpeg("-f", "lavfi", "-i", "color=red:s=640x480", "-frames:v", "1", tmp_path / "cenas" / "2 lua d'água.png")
    return tmp_path


def test_monta_em_ordem_com_minutos_e_sem_fila(folder):
    assert coletanea.main(["--pasta", str(folder)]) == 0
    (target,) = (folder / "pronto").glob("*.mp4")
    info = mix_video.probe(target)
    assert info.duration == pytest.approx(84, abs=0.3)  # 3 x 30 s menos 2 passagens de 3 s
    assert info.video[1:4] == (320, 180, "25/1")
    assert coletanea_video._frames(target) == pytest.approx(84 * 25, abs=3)
    assert target.with_suffix(".txt").read_text(encoding="utf-8") == "0:00 Teu Redil\n0:27 Tua Presença\n0:54 Ainda Há Luz\n"
    assert not list((folder / "pronto").glob("montando-*"))
    assert publish.load() == []


def test_volume_fica_igual(folder, tmp_path):
    coletanea.main(["--pasta", str(folder)])
    (target,) = (folder / "pronto").glob("*.mp4")
    levels = []
    for number, start in enumerate((5, 32, 59)):
        ffmpeg("-ss", start, "-t", 15, "-i", target, "-vn", tmp_path / f"{number}.wav")
        levels.append(coletanea_video.measure(tmp_path / f"{number}.wav")[1])
    assert levels == pytest.approx([coletanea_video.LOUDNESS] * 3, abs=1)


def test_simular_nao_monta(folder, capsys):
    assert coletanea.main(["--pasta", str(folder), "--simular"]) == 0
    assert "1. Teu Redil\n2. Tua Presença\n3. Ainda Há Luz" in capsys.readouterr().out
    assert not (folder / "pronto").exists()


def test_pasta_vazia_explica_o_que_fazer(tmp_path, capsys):
    assert coletanea.main(["--pasta", str(tmp_path / "nova")]) == 1
    assert "Não precisa numerar" in capsys.readouterr().out
    assert (tmp_path / "nova" / "musicas").is_dir()


def test_arquivo_estragado_diz_o_nome(folder, capsys):
    (folder / "musicas" / "3 quebrada.mp3").write_bytes(b"nada")
    assert coletanea.main(["--pasta", str(folder)]) == 1
    assert "3 quebrada.mp3" in capsys.readouterr().out
    assert not list(folder.glob("pronto/*.mp4"))


def test_cenas_entram_com_as_musicas():
    assert coletanea_video.scene_starts([0, 10, 20, 30], 40, 2) == [0, 20]
    assert coletanea_video.scene_starts([0, 10], 40, 4) == [0, 10, 20, 30]


def test_ordena_sozinho_pela_lista(tmp_path):
    music, order = tmp_path / "musicas", tmp_path / "ordem.txt"
    (music / "Sopro de Vida").mkdir(parents=True)
    (music / "Sopro de Vida" / "musica.mp3").touch()
    for name in ("Ainda Há Luz _ Louvor gospel.mp4", "zeta.mp3", "tua presenca.mp3", "MEU REFÚGIO (1).mp3",
                 "Tua Presença.mp4", "Alfa.mp3", "leia.txt"):
        (music / name).touch()
    songs = coletanea_ordem.in_order(music, order)
    assert [coletanea_ordem.title_of(song, order) for song in songs] == [
        "Meu Refúgio", "Tua Presença", "Sopro de Vida", "Ainda Há Luz", "Alfa", "zeta"]


def test_lista_pode_ser_mudada_e_numero_vale_mais(tmp_path):
    music, order = tmp_path / "musicas", tmp_path / "ordem.txt"
    music.mkdir()
    order.write_text("\ufeffAinda Há Luz\n\nMeu Refúgio\n", encoding="utf-8")
    for name in ("Meu Refúgio.mp3", "Ainda Há Luz.mp3", "01 Outra.mp3"):
        (music / name).touch()
    assert [path.name for path in coletanea_ordem.in_order(music, order)] == [
        "01 Outra.mp3", "Ainda Há Luz.mp3", "Meu Refúgio.mp3"]


def test_cenas_da_mais_clara_para_a_mais_escura(tmp_path):
    for name, color in (("a", "black"), ("b", "white"), ("c", "gray")):
        ffmpeg("-f", "lavfi", "-i", f"color={color}:s=64x64", "-frames:v", "1", tmp_path / f"{name}.png")
    assert [path.stem for path in coletanea_ordem.scenes_in_order(tmp_path)] == ["b", "c", "a"]


def test_clipe_curto_passa_em_camera_lenta(tmp_path):
    for name, seconds in (("curto", 4), ("longo", 8)):
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=160x90:r=24:d={seconds}", "-pix_fmt", "yuv420p", tmp_path / f"{name}.mp4")
    sizes = [coletanea_video.prepare_scene(tmp_path / f"{name}.mp4", tmp_path / f"loop-{name}.mp4") / 25
             for name in ("curto", "longo")]
    assert 8 <= sizes[0] <= 9.1 and sizes[1] == 7


def test_titulo_sem_tracinho_embaixo(tmp_path):
    assert coletanea_ordem.title_of(tmp_path / "Honra_que_abençoa.mp3", tmp_path / "ordem.txt") == "Honra que abençoa"
