# Última palavra atrasada: o alinhador às vezes a joga para depois de um solo, quando ela foi cantada logo após a penúltima.
import json
from collections.abc import Callable
from pathlib import Path

import librosa
import numpy as np

from engine.schema import write_song
from engine.sync_check import stretch_warning

STEP = 0.1  # segundos de cada medida de volume
GAP = 3.0  # só mexe se a última palavra começar tanto tempo depois da penúltima
HELD = 1.0  # a voz precisa continuar por isto depois da penúltima (é a última palavra sendo cantada)
PAUSE = 1.0  # e depois parar por isto, antes de onde o alinhador pôs a palavra
# shortcut: "parou" é 20 dB abaixo da voz do próprio verso; medido em uma música, subir se o solo vazar muito na voz separada
DROP = 20.0
PRESENT = 10.0  # se onde o alinhador pôs a palavra a voz está a menos disto da do verso, ela está certa


def loudness(audio: Path) -> np.ndarray:
    """Volume em dB a cada STEP segundos."""
    samples, rate = librosa.load(str(audio), sr=16000)
    size = int(rate * STEP)
    blocks = samples[: len(samples) // size * size].reshape(-1, size)
    return 20 * np.log10(np.sqrt((blocks ** 2).mean(axis=1)) + 1e-9)


def held_end(levels: np.ndarray, line_start: float, previous_end: float, last_start: float,
             last_end: float) -> float | None:
    """Segundo em que a voz parou, se a última palavra foi cantada antes disso; None se não for o caso."""
    if last_start - previous_end <= GAP:
        return None
    first, after, limit = (int(round(t / STEP)) for t in (line_start, previous_end, last_start))
    sung = levels[first:after]
    if not len(sung):
        return None
    placed = levels[limit:max(int(round(last_end / STEP)), limit + 1)]
    if len(placed) and np.median(placed) >= np.median(sung) - PRESENT:  # há voz ali: foi cantada depois de uma pausa
        return None
    quiet = levels[after:limit] < np.median(sung) - DROP
    needed, run = int(PAUSE / STEP), 0
    for index, silent in enumerate(quiet):
        run = run + 1 if silent else 0
        if run == needed:
            stop = index - needed + 1
            return round(previous_end + stop * STEP, 3) if stop * STEP >= HELD else None
    return None


def fix_lines(lines: list[dict], levels: Callable[[], np.ndarray]) -> list[str]:
    """Corrige os versos no lugar e devolve o texto dos corrigidos. Rodar de novo não muda nada."""
    fixed, db = [], None
    for line in lines:
        words = line["words"]
        if len(words) < 2 or words[-1]["start"] - words[-2]["end"] <= GAP:
            continue
        db = levels() if db is None else db  # o áudio só é lido se houver verso suspeito
        end = held_end(db, line["start"], words[-2]["end"], words[-1]["start"], words[-1]["end"])
        if end is not None:
            words[-1]["start"], words[-1]["end"] = words[-2]["end"], end
            line["end"] = end
            fixed.append(line["text"])
    return fixed


def repair(song_path: Path, voice: Path) -> str | None:
    """Corrige um song.json já alinhado (cache). Devolve a nota da etapa, ou None se nada mudou."""
    if not voice.exists():
        return None
    song = json.loads(song_path.read_text(encoding="utf-8"))
    fixed = fix_lines(song["lines"], lambda: loudness(voice))
    if not fixed:
        return None
    write_song(song_path, song)  # troca o arquivo inteiro: um corte no meio não deixa JSON truncado
    warning = song_path.parent / "aviso-sincronia.txt"
    if warning.exists() and any(f'"{text}"' in warning.read_text(encoding="utf-8") for text in fixed):
        other = stretch_warning(song["lines"])  # o aviso citava só o primeiro verso esticado: pode haver outro
        if other:
            warning.write_text(other, encoding="utf-8")
        else:
            warning.unlink()
    return f"última palavra corrigida em {len(fixed)} verso(s)"
