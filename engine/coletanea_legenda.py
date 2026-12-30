# Legenda da coletânea: um verso por vez, entrando e saindo devagar, gravado no vídeo pelo FFmpeg.
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

FONT = Path(__file__).resolve().parent / "fonts" / "playfair-display.ttf"
BEFORE = 0.3  # segundos que o verso aparece antes de ser cantado
AFTER = 0.8  # segundos que ele fica na tela depois de cantado
MIN_VERSE = 0.3  # verso mais curto que isso não foi achado no áudio: não aparece
HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Alignment, MarginL, MarginR, MarginV, BorderStyle, Outline, Shadow
Style: Letra,Playfair Display,68,&H14DCEEF7,&H70101010,&H80000000,0,2,200,200,120,1,1.5,2
[Events]
Format: Layer, Start, End, Style, Text
"""


def on_timeline(lines: list[dict], start: float, end: float) -> list[tuple[float, float, str]]:
    """Versos de uma música nos tempos da coletânea, sem um passar por cima do outro."""
    sung = [line for line in lines if line["end"] - line["start"] >= MIN_VERSE and start + line["start"] < end]
    following = [start + line["start"] - BEFORE for line in sung[1:]] + [end]
    return [(max(start, start + line["start"] - BEFORE), min(start + line["end"] + AFTER, limit, end), line["text"])
            for line, limit in zip(sung, following)]


def _stamp(seconds: float) -> str:
    cents = round(seconds * 100)
    return f"{cents // 360000}:{cents // 6000 % 60:02d}:{cents // 100 % 60:02d}.{cents % 100:02d}"


def script(verses: list[tuple[float, float, str]]) -> str:
    rows = (f"Dialogue: 0,{_stamp(start)},{_stamp(end)},Letra,{{\\fad(500,400)}}{re.sub(r'[{}]', '', text).replace(chr(92), '/').strip().rstrip(',')}"
            for start, end, text in verses if end > start)
    return HEADER + "\n".join(rows) + "\n"


def burn(source: Path, verses: list[tuple[float, float, str]], total: float, target: Path) -> None:
    """Regrava a imagem com a letra e copia o som. Sai com nome provisório até terminar."""
    program = shutil.which("ffmpeg")
    if not program:
        raise RuntimeError("não encontrei o FFmpeg neste computador: instale o FFmpeg e tente de novo")
    part = target.with_suffix(".tmp.mp4")
    try:
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            (work / "letra.ass").write_text(script(verses), encoding="utf-8")
            shutil.copy(FONT, work)
            # roda dentro da pasta: o filtro não aceita bem caminhos do Windows, como C:\\...
            command = [program, "-y", "-hide_banner", "-nostats", "-loglevel", "error", "-progress", "pipe:1",
                       "-i", str(source.resolve()), "-vf", "ass=letra.ass:fontsdir=.", "-c:v", "libx264", "-preset", "fast",
                       "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(part.resolve())]
            _follow(command, work, total)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def _follow(command: list[str], work: Path, total: float) -> None:
    """Roda o FFmpeg mostrando quanto já foi feito, de 5 em 5 por cento."""
    with open(work / "erro.txt", "w+", encoding="utf-8", errors="replace") as errors:
        shown = 0
        with subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE, stderr=errors, text=True) as running:
            for line in running.stdout:
                if found := re.match(r"out_time_us=(\d+)", line):
                    percent = int(int(found[1]) / 1_000_000 / total * 20) * 5
                    if shown < percent <= 100:
                        shown = percent
                        print(f"{percent}%", flush=True)
        if running.returncode:
            errors.seek(0)
            raise RuntimeError(f"o FFmpeg parou: {errors.read().strip()[-400:]}")
