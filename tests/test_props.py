# Testes do props.json: cópia do áudio, clip, nome sem acentos e validação do song.json.
import json
import re
from pathlib import Path

import pytest

from engine.props import BACKGROUNDS, ROOT, build_props


def valid_song() -> dict:
    return {
        "version": 1,
        "language": "pt",
        "audio": {"file": "musica.mp3", "duration": 10.0, "bpm": 96.0},
        "lines": [
            {"id": 0, "text": "Primeiro verso", "section": "verse", "start": 1.0, "end": 2.5,
             "words": [{"text": "Primeiro", "start": 1.0, "end": 1.5}, {"text": "verso", "start": 1.5, "end": 2.5}]},
        ],
        "theme": None,
    }


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path, Path]:
    song = tmp_path / "song.json"
    song.write_text(json.dumps(valid_song()), encoding="utf-8")
    audio = tmp_path / "Tua Presença.mp3"
    audio.write_bytes(b"ID3fake")
    return song, audio, tmp_path / "public"


def test_com_clip_copia_audio_e_monta_contrato(files):
    song, audio, public = files
    props = build_props(song, audio, "highlight", "solid", (1.0, 5.0), public_audio=public)
    assert props["audioFile"].startswith("audio/tua-presenca-") and props["audioFile"].endswith(".mp3")
    assert (public / props["audioFile"].removeprefix("audio/")).read_bytes() == b"ID3fake"
    assert props["clip"] == {"start": 1.0, "end": 5.0}
    assert props["style"] == {"subtitle": "highlight", "background": "solid"}
    assert props["song"]["version"] == 1


def test_sem_clip_fica_null(files):
    song, audio, public = files
    assert build_props(song, audio, public_audio=public)["clip"] is None


def test_fundo_padrao_e_gradiente(files):
    song, audio, public = files
    assert build_props(song, audio, public_audio=public)["style"]["background"] == "gradient"


def test_fundo_aurora_e_aceito(files):
    song, audio, public = files
    assert build_props(song, audio, background="aurora", public_audio=public)["style"]["background"] == "aurora"


def test_fundo_aurora_gl_e_aceito(files):
    song, audio, public = files
    assert build_props(song, audio, background="aurora-gl", public_audio=public)["style"]["background"] == "aurora-gl"


def test_fundo_sunrise_e_aceito(files):
    song, audio, public = files
    assert build_props(song, audio, background="sunrise", public_audio=public)["style"]["background"] == "sunrise"


def test_lista_de_fundos_bate_com_o_tipo_do_renderer():
    types = (ROOT / "renderer" / "src" / "types.ts").read_text(encoding="utf-8")
    listed = re.search(r'background: ("[\w-]+"(?:\s*\|\s*"[\w-]+")*)', types).group(1)
    assert set(re.findall(r'"([\w-]+)"', listed)) == BACKGROUNDS


def test_song_invalido_e_recusado(files):
    song, audio, public = files
    bad = valid_song()
    bad["version"] = 2
    song.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="song.json inválido"):
        build_props(song, audio, public_audio=public)


def test_estilo_fundo_e_clip_invalidos_sao_recusados(files):
    song, audio, public = files
    with pytest.raises(ValueError, match="estilo"):
        build_props(song, audio, "xpto", public_audio=public)
    with pytest.raises(ValueError, match="fundo"):
        build_props(song, audio, background="radial", public_audio=public)
    with pytest.raises(ValueError, match="clip"):
        build_props(song, audio, clip=(5.0, 1.0), public_audio=public)
    with pytest.raises(ValueError, match="clip"):
        build_props(song, audio, clip=(0.0, 999.0), public_audio=public)


def test_fundo_imagem_copia_a_imagem_e_grava_o_caminho(files, tmp_path):
    song, audio, public = files
    slug_dir = tmp_path / "output" / "musica-abc"
    slug_dir.mkdir(parents=True)
    image_file = slug_dir / "background.jpg"
    image_file.write_bytes(b"jpg")
    props = build_props(song, audio, "karaoke", "image", None, public_audio=public,
                        background_image=image_file, public_bg=tmp_path / "bg")
    assert props["style"]["background"] == "image"
    assert props["backgroundFile"].startswith("bg/musica-abc-")
    assert (tmp_path / props["backgroundFile"]).read_bytes() == b"jpg"
    image_file.write_bytes(b"outra")  # trocar a imagem muda o props (e o vídeo é refeito)
    again = build_props(song, audio, "karaoke", "image", None, public_audio=public,
                        background_image=image_file, public_bg=tmp_path / "bg")
    assert again["backgroundFile"] != props["backgroundFile"]


def test_fundo_imagem_sem_arquivo_e_recusado(files, tmp_path):
    song, audio, public = files
    with pytest.raises(ValueError, match="sem o arquivo"):
        build_props(song, audio, "karaoke", "image", None, public_audio=public, public_bg=tmp_path / "bg")


def test_fundo_que_nao_e_imagem_nao_grava_caminho(files):
    song, audio, public = files
    assert "backgroundFile" not in build_props(song, audio, "highlight", "solid", None, public_audio=public)


def test_formato_horizontal_grava_a_chave_e_o_nome_16x9(files, tmp_path):
    from engine.names import variant_name
    song, audio, public = files
    props = build_props(song, audio, "karaoke", "solid", None, public_audio=public, fmt="horizontal")
    assert props["format"] == "horizontal"
    assert "backgroundFile" not in props
    assert variant_name("karaoke", "solid", None, "horizontal") == "karaoke-solid-16x9"


def test_formato_vertical_nao_muda_o_props(files):
    song, audio, public = files
    props = build_props(song, audio, "karaoke", "solid", None, public_audio=public)
    assert "format" not in props


def test_titulo_entra_no_props_e_sem_titulo_nao_aparece(files):
    song, audio, public = files
    assert build_props(song, audio, public_audio=public, title="Tua Presença")["title"] == "Tua Presença"
    assert "title" not in build_props(song, audio, public_audio=public)


def test_copias_antigas_em_public_sao_apagadas(files):
    import os
    song, audio, public = files
    public.mkdir(parents=True, exist_ok=True)
    velho, novo = public / "velho.mp3", public / "novo.mp3"
    velho.write_bytes(b"a")
    novo.write_bytes(b"b")
    os.utime(velho, (0, 0))
    build_props(song, audio, public_audio=public)
    assert not velho.exists() and novo.exists()
