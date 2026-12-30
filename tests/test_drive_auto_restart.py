# Drive automático: reiniciar não perde músicas da fila, e a transcrição nunca passa por cima da letra do usuário.
from types import SimpleNamespace

from test_drive_auto import FilaFalsa, musica, pasta, varrer  # noqa: F401 (pasta é fixture)
from test_drive_auto_letra import FilaFalsa as FilaLetra
from web import drive_auto


class FilaParada(FilaFalsa):
    """Os jobs ficam na fila: o PC reinicia antes de eles terminarem."""

    def create(self, *args, **kwargs) -> SimpleNamespace:
        self.criados.append((args, kwargs))
        return SimpleNamespace(status="queued")


def test_reinicio_com_jobs_na_fila_gera_de_novo(pasta):
    musica(pasta)
    state: dict = {}
    antes = FilaParada()
    varrer(antes, pasta, state, {}, vezes=5)
    assert len(antes.criados) == 2 and state == {}  # em andamento: não repete e ainda não marca como feita
    depois = FilaParada()  # processo novo: só o estado do disco sobrevive
    varrer(depois, pasta, drive_auto.load_state() or {}, {})
    assert len(depois.criados) == 2


def test_marca_como_feita_quando_todos_os_jobs_terminam(pasta):
    musica(pasta)
    fila, state, waiting = FilaParada(), {}, {}
    varrer(fila, pasta, state, waiting)
    jobs, _ = fila.gerando["Musica A"]
    jobs[0].status = "done"
    varrer(fila, pasta, state, waiting, vezes=1)
    assert state == {}  # falta o segundo formato
    jobs[1].status = "error"
    varrer(fila, pasta, state, waiting, vezes=1)
    assert "Musica A" in state and drive_auto.load_state() == state
    assert len(fila.criados) == 2


def test_txt_que_chega_durante_a_transcricao_vence(pasta, tmp_path):
    folder = pasta / "Musica A"
    folder.mkdir()
    (folder / "a.mp3").write_bytes(b"mp3")
    for name in ("letra.txt", "minha.txt"):
        fila, transcribing = FilaLetra(), {}
        drive_auto.scan_once(fila, pasta, {}, waiting := {}, "full", transcribing)
        drive_auto.scan_once(fila, pasta, {}, waiting, "full", transcribing)
        (folder / name).write_text("letra do usuario", encoding="utf-8")
        texto = tmp_path / "t.txt"
        texto.write_text("letra da maquina", encoding="utf-8")
        fila.job_letra.status, fila.job_letra.transcript = "done", texto
        drive_auto.finish_transcriptions(pasta, {}, transcribing)
        assert [(p.name, p.read_text(encoding="utf-8")) for p in folder.glob("*.txt")] == [(name, "letra do usuario")]
        (folder / name).unlink()
