# Gerador noturno com problemas: letra recusada, letra corrigida e queda durante a cópia. Nada é pago.
import shutil

import docx
import httpx
import pytest

from engine import generate, media_api
from engine.songbook import Song
from tests.test_generator import jpeg
from web import telegram


@pytest.fixture
def night(tmp_path, monkeypatch):
    """Duas letras; devolve (escreve o documento, entrada do Drive, pedidos de música, avisos)."""
    lyrics, inbox = tmp_path / "letras.docx", tmp_path / "entrada"
    inbox.mkdir()

    def write(*songs):
        document = docx.Document()
        for title, verse in songs:
            for line in [f"TÍTULO: {title}", "Estrofe 1", verse]:
                document.add_paragraph(line)
        document.save(str(lyrics))

    write(("Um", "velho"), ("Dois", "verso"))
    monkeypatch.setattr(generate, "WORK", tmp_path / "trabalho")
    monkeypatch.setattr(generate, "USED", tmp_path / "trabalho" / "usadas.json")
    monkeypatch.setattr(generate, "load_dotenv", lambda *a: None)
    monkeypatch.setenv("LYRICS_DOCX", str(lyrics))
    monkeypatch.setenv("DRIVE_INPUT_DIR", str(inbox))
    asked, told = [], []
    monkeypatch.setattr(media_api, "generate_music",
                        lambda song, task: asked.append((song.title, song.lyrics_text())) or b"mp3" * 100)
    monkeypatch.setattr(media_api, "generate_image", lambda song, ratio: jpeg())
    monkeypatch.setattr(telegram, "send", lambda text: told.append(text) or True)
    return write, inbox, asked, told


def refuse(monkeypatch, name, title):
    real = getattr(media_api, name)

    def fake(song, other):
        if song.title == title:
            raise media_api.SongRefused("recusada pela moderação")
        return real(song, other)

    monkeypatch.setattr(media_api, name, fake)


def test_letra_recusada_nao_segura_as_outras(night, monkeypatch):
    _, inbox, _, told = night
    refuse(monkeypatch, "generate_music", "Um")
    assert generate.main([]) == 1
    assert [path.name for path in inbox.iterdir()] == ["Dois"]
    assert len(told) == 1 and "Um" in told[0]


def test_recusa_na_capa_paga_uma_musica_so_e_amanha_vem_a_proxima(night, monkeypatch):
    _, inbox, asked, told = night
    refuse(monkeypatch, "generate_image", "Um")
    assert generate.main([]) == 1
    assert [title for title, _ in asked] == ["Um"] and list(inbox.iterdir()) == [] and told
    assert generate.main([]) == 0
    assert [title for title, _ in asked] == ["Um", "Dois"]


def test_erro_geral_para_a_noite_e_avisa(night, monkeypatch):
    _, inbox, _, told = night
    tried = []

    def broke(song, task):
        tried.append(song.title)
        raise RuntimeError("Treblo respondeu 402")

    monkeypatch.setattr(media_api, "generate_music", broke)
    assert generate.main(["--count", "2"]) == 1
    assert tried == ["Um"] and "402" in told[0]


def test_letra_corrigida_depois_da_falha_vai_para_o_video(night, monkeypatch):
    write, inbox, asked, _ = night
    with monkeypatch.context() as patch:
        refuse(patch, "generate_music", "Um")
        generate.main([])
    write(("Um", "novo"))
    assert generate.main([]) == 0
    assert "novo" in (inbox / "Um" / "letra.txt").read_text(encoding="utf-8")


def test_letra_de_musica_ja_pedida_nao_muda(night, monkeypatch):
    write, inbox, _, _ = night

    def pending(song, task):
        task.write_text("abc", encoding="utf-8")
        raise RuntimeError("ainda não ficou pronta")

    with monkeypatch.context() as patch:
        patch.setattr(media_api, "generate_music", pending)
        generate.main([])
    write(("Um", "novo"))
    assert generate.main([]) == 0
    assert "velho" in (inbox / "Um" / "letra.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("moment", ["no meio do MP3", "antes de marcar como usada"])
def test_queda_na_entrega_nao_duplica_nem_deixa_mp3_cortado(night, monkeypatch, moment):
    _, inbox, asked, _ = night
    real = shutil.copyfile

    def cut(source, target):
        if source.name == "musica.mp3":
            target.write_bytes(b"mp")
            raise OSError("disco cheio")
        return real(source, target)

    with monkeypatch.context() as patch:
        if moment == "no meio do MP3":
            patch.setattr(generate.shutil, "copyfile", cut)
            assert generate.main([]) == 1
            assert not (inbox / "Um" / "musica.mp3").exists()
        else:
            patch.setattr(generate, "save_used", lambda used: (_ for _ in ()).throw(KeyboardInterrupt()))
            with pytest.raises(KeyboardInterrupt):
                generate.main([])
    assert generate.main([]) == 0
    assert [path.name for path in inbox.iterdir()] == ["Um"] and len(asked) == 1
    assert (inbox / "Um" / "musica.mp3").read_bytes() == b"mp3" * 100
    assert sorted(path.name for path in (inbox / "Um").iterdir()) == sorted(generate.FILES)


@pytest.mark.parametrize("text,refused", [('{"code": "moderation_blocked"}', True),
                                          ('{"code": "billing_hard_limit_reached"}', False)])
def test_so_recusa_de_conteudo_na_capa_e_da_musica(monkeypatch, text, refused):
    monkeypatch.setenv("OPENAI_API_KEY", "teste")
    monkeypatch.setattr(media_api.httpx, "post", lambda *a, **k: httpx.Response(400, text=text))
    with pytest.raises(RuntimeError) as error:
        media_api.generate_image(Song("T", False, lines=["verso"]), "16x9")
    assert isinstance(error.value, media_api.SongRefused) == refused


@pytest.mark.parametrize("saved", [True, False])
def test_pedido_sumido_so_e_da_musica_se_for_antigo(tmp_path, monkeypatch, saved):
    def answer(request):
        if request.method == "POST":
            return httpx.Response(200, json={"task_id": "abc"})
        return httpx.Response(404)

    client = httpx.Client
    monkeypatch.setattr(media_api.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(answer), **kw))
    monkeypatch.setenv("TREBLO_API_KEY", "teste")
    task = tmp_path / "musica.task"
    if saved:
        task.write_text("abc", encoding="utf-8")
    with pytest.raises(RuntimeError) as error:
        media_api.generate_music(Song("T", False, lines=["verso"]), task)
    assert isinstance(error.value, media_api.SongRefused) == saved and task.exists()
