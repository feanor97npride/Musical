import threading
from types import SimpleNamespace

from engine import mix, publish
from tests.test_mix import drive, video  # noqa: F401
from web import delivery


def test_musica_pronta_no_site_monta_o_mix_a_parte(drive, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MIX_AUTO", "3")
    monkeypatch.delenv("DRIVE_OUTPUT_DIR", raising=False)
    monkeypatch.setattr(delivery, "queue_youtube", lambda job: None)
    mix.auto()  # liga o automático: as três que existiam ficam de fora
    for age, slug in enumerate(("um", "dois", "tres"), 10):
        (mix.OUTPUT.parent / "entrada" / slug).mkdir()
        video(slug, age)
    ready = mix.OUTPUT / "tres-abcd1234" / "video.mp4"
    before = set(threading.enumerate())  # outros testes deixam threads que não terminam
    delivery.deliver_ready(SimpleNamespace(library_name="tres", format="horizontal", ready_videos=[ready]))
    for thread in set(threading.enumerate()) - before:
        thread.join(timeout=60)
    (item,) = publish.load()
    assert item["mix"]["titles"] == ["um", "dois", "tres"]
