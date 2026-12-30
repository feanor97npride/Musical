# Testes da capa: quadro do refrão dentro do vídeo, e a capa com o mesmo nome da cópia para postar.
from pathlib import Path

from engine.cover import FPS, cover_frame, cover_path
from engine.export import exported_path


def song(lines: list[dict], duration: float = 100.0) -> dict:
    return {"audio": {"duration": duration}, "lines": lines}


def line(start: float, end: float, section: str) -> dict:
    return {"section": section, "start": start, "end": end}


def test_quadro_e_o_meio_do_primeiro_refrao():
    assert cover_frame(song([line(10, 20, "verse"), line(30, 40, "chorus"), line(50, 60, "chorus")]), None) == round(35 * FPS)


def test_sem_refrao_usa_um_terco_da_musica():
    assert cover_frame(song([line(1, 2, "verse")]), None) == round(100 / 3 * FPS)


def test_corte_mede_o_quadro_a_partir_do_inicio_do_trecho():
    lines = [line(10, 20, "verse"), line(30, 40, "chorus")]
    assert cover_frame(song(lines), (25.0, 45.0)) == round((35 - 25) * FPS)


def test_corte_usa_o_refrao_dele_e_nao_o_primeiro_da_musica():
    lines = [line(10, 14, "chorus"), line(70, 80, "chorus")]
    assert cover_frame(song(lines), (60.0, 90.0)) == round((75 - 60) * FPS)


def test_corte_sem_refrao_dele_usa_um_terco_do_trecho():
    assert cover_frame(song([line(30, 40, "chorus")]), (60.0, 90.0)) == round(10 * FPS)


def test_capa_tem_o_nome_da_copia_com_jpg(tmp_path: Path):
    video = tmp_path / "video-karaoke-gradient.mp4"
    audio = tmp_path / "Minha Música.mp3"
    assert cover_path(video, audio) == exported_path(video, audio).with_suffix(".jpg")


def test_pacote_zip_leva_a_capa_com_o_nome_da_parte(tmp_path: Path):
    import zipfile

    from engine.export import part_name
    from web.jobs import Job
    from web.pacote import build_pack

    folder = tmp_path / "output" / "slug"
    folder.mkdir(parents=True)
    audio = tmp_path / "job" / "musica-a.mp3"
    video = folder / "video-karaoke-gradient.mp4"
    video.write_bytes(b"mp4")
    copia = exported_path(video, audio)
    copia.parent.mkdir(exist_ok=True)
    copia.write_bytes(b"copia")
    copia.with_suffix(".jpg").write_bytes(b"capa")
    job = Job("id", folder, audio, "karaoke", "gradient", None, video=video, ready_videos=[video])
    with zipfile.ZipFile(build_pack(job)) as archive:
        assert archive.read(part_name(audio, 1, 1).replace(".mp4", ".jpg")) == b"capa"
