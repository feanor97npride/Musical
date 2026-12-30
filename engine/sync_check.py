# Sinais de que o alinhador não achou a letra no áudio. Só avisa: quem decide é quem assiste.
from pathlib import Path
from statistics import median

PREFIX = "aviso: a legenda pode estar fora de sincronia"
# shortcut: limites medidos com voz sintetizada e uma música real (letra certa: confiança mediana 0,93; errada: 0,02 e 36% dos
# versos sem tempo); calibrar com as músicas de docs/TESTES.md
MAX_UNPLACED = 0.3
MIN_CONFIDENCE = 0.1
LONG_VERSE = 15.0  # segundos; com mais de SLOW_WORD por palavra, o verso foi esticado (falta letra ali)
SLOW_WORD = 2.5


def sync_warning(words, lines=()) -> str | None:
    """words: palavras do stable-ts (start, end e probability). lines: versos já montados (start, end, words)."""
    if not words:
        return None
    unplaced = sum(float(word.end) - float(word.start) <= 0.001 for word in words) / len(words)
    scores = [float(word.probability) for word in words if getattr(word, "probability", None) is not None]
    if unplaced <= MAX_UNPLACED and (not scores or median(scores) >= MIN_CONFIDENCE):
        return stretch_warning([{"text": line.text, "start": line.start, "end": line.end, "words": line.words} for line in lines])
    return (f"{PREFIX}: o alinhador não reconheceu bem a letra ({unplaced:.0%} das palavras sem tempo). "
            "Confira se a letra é a desta música, completa e sem abreviações como (2x)")


def stretch_warning(lines: list[dict]) -> str | None:
    """Aviso sobre o primeiro verso que ficou tempo demais na tela (versos do song.json)."""
    for line in lines:
        seconds = line["end"] - line["start"]
        if seconds > max(LONG_VERSE, SLOW_WORD * len(line["words"])):
            return (f"{PREFIX}: o verso \"{line['text']}\" ficou na tela por {seconds:.0f} s. "
                    "Se não for uma nota muito longa ou um solo, confira se falta letra ali (refrão repetido precisa ser escrito de novo)")
    return None


def save_warning(out_dir: Path, warning: str | None) -> None:
    """Guarda (ou apaga) o aviso ao lado do song.json, para ele voltar quando o alinhamento vier do cache."""
    path = out_dir / "aviso-sincronia.txt"
    if warning:
        path.write_text(warning, encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def show_warning(out_dir: Path) -> None:
    path = out_dir / "aviso-sincronia.txt"
    if path.exists():
        print(path.read_text(encoding="utf-8"))
