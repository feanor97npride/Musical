# Testes do gerador noturno: escolha das letras, pasta entregue ao Drive e uso da imagem 9:16. Nada é pago.
import io

import docx
import pytest
from PIL import Image

from engine import generate, media_api
from engine.lyrics import parse_lyrics, unknown_markers
from engine.songbook import eligible, parse_docx, title_key
from web import drive_auto


def jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (640, 360), "navy").save(buffer, "JPEG")
    return buffer.getvalue()


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    document = docx.Document()
    for line in ["done TÍTULO: Já Foi", "Estrofe 1", "linha", "TÍTULO: Ja foi!", "linha",
                 "TÍTULO: Fruto que Permanece", "TEMA: permanecer", "Tom: G | Andamento: 72 bpm",
                 "Estrofe 1", "primeiro verso", "Refrão:", "o refrão", "TÍTULO: fruto que permanece", "outra"]:
        document.add_paragraph(line)
    lyrics, inbox = tmp_path / "letras.docx", tmp_path / "entrada"
    document.save(str(lyrics))
    inbox.mkdir()
    monkeypatch.setattr(generate, "WORK", tmp_path / "trabalho")
    monkeypatch.setattr(generate, "USED", tmp_path / "trabalho" / "usadas.json")
    monkeypatch.setattr(generate, "load_dotenv", lambda *a: None)
    monkeypatch.setenv("LYRICS_DOCX", str(lyrics))
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(inbox))
    return lyrics, inbox


def test_so_escolhe_letra_livre_com_titulo_unico(ambiente):
    free = eligible(parse_docx(ambiente[0]), set())
    assert [song.title for song in free] == ["Fruto que Permanece"]
    text = free[0].lyrics_text()
    assert unknown_markers(text) == [] and [line["section"] for line in parse_lyrics(text)] == ["verse", "chorus"]
    assert media_api.music_request(free[0])["bpm"] == 72
    assert eligible(parse_docx(ambiente[0]), {title_key("Fruto que Permanece")}) == []


def test_falha_na_capa_nao_paga_a_musica_de_novo(ambiente, monkeypatch):
    paid = []
    monkeypatch.setattr(media_api, "generate_music", lambda song: paid.append(song.title) or b"mp3")

    def sem_saldo(song, ratio):
        raise RuntimeError("sem saldo")

    monkeypatch.setattr(media_api, "generate_image", sem_saldo)
    assert generate.main([]) == 1
    assert list(ambiente[1].iterdir()) == [] and generate.load_used() == set()
    monkeypatch.setattr(media_api, "generate_image", lambda song, ratio: jpeg())
    assert generate.main([]) == 0
    assert paid == ["Fruto que Permanece"]
    folder = ambiente[1] / "Fruto que Permanece"
    assert sorted(path.name for path in folder.iterdir()) == sorted(generate.FILES)
    assert generate.load_used() == {"fruto que permanece"}


def test_drive_usa_a_imagem_vertical_no_video_vertical(tmp_path):
    folder = tmp_path / "Musica"
    folder.mkdir()
    for name, data in [("musica.mp3", b"mp3"), ("letra.txt", b"verso"), ("capa-16x9.jpg", b"wide"),
                       ("capa-9x16.jpg", b"tall"), ("miniatura.jpg", b"thumb")]:
        (folder / name).write_bytes(data)
    created = []
    queue = type("Fila", (), {"create": lambda self, *args, **kw: created.append(args)})()
    drive_auto.create_jobs(queue, tmp_path, "Musica", "full")
    assert [(args[8], args[7][0]) for args in created] == [("horizontal", b"wide"), ("vertical", b"tall")]
    assert "capa-9x16.jpg" in drive_auto.signature(folder)
