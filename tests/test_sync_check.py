# Aviso de sincronia: só quando o alinhador claramente não achou a letra, e ele volta quando o cache é usado.
from types import SimpleNamespace

from engine.sync_check import PREFIX, save_warning, show_warning, sync_warning
from web.jobs import Job


def words(n_placed: int, n_unplaced: int, probability: float = 0.9):
    placed = [SimpleNamespace(start=i, end=i + 0.5, probability=probability) for i in range(n_placed)]
    return placed + [SimpleNamespace(start=9.0, end=9.0, probability=probability) for _ in range(n_unplaced)]


def test_alinhamento_bom_nao_avisa():
    assert sync_warning(words(56, 1)) is None


def test_muitas_palavras_sem_tempo_ou_confianca_baixa_avisam():
    assert sync_warning(words(13, 39)).startswith(PREFIX)
    assert sync_warning(words(50, 0, probability=0.01)).startswith(PREFIX)


def test_aviso_fica_guardado_e_some_no_alinhamento_bom(tmp_path, capsys):
    save_warning(tmp_path, "aviso: x")
    show_warning(tmp_path)
    assert capsys.readouterr().out == "aviso: x\n"
    save_warning(tmp_path, None)
    show_warning(tmp_path)
    assert capsys.readouterr().out == ""


def test_job_guarda_o_aviso_lido_da_pipeline(tmp_path):
    job = Job("id", tmp_path, tmp_path / "a.mp3", "karaoke", "gradient", None)
    job.read_line(f"{PREFIX}: confira a letra")
    assert job.warning.startswith(PREFIX)


def test_verso_esticado_avisa_letra_incompleta():
    normal = SimpleNamespace(text="um dois", start=0.0, end=4.0, words=[1, 2])
    longo = SimpleNamespace(text="três quatro", start=39.4, end=56.9, words=[1, 2])
    assert sync_warning(words(56, 1), [normal]) is None
    assert "três quatro" in sync_warning(words(56, 1), [normal, longo])
