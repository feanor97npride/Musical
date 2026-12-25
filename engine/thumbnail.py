# Miniatura do YouTube: escreve o título e o nome do canal sobre a capa 16:9, com acentos sempre corretos.
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = (1280, 720)
CREAM, GOLD = "#FFF1DC", "#E8B65A"
SERIF = ("C:/Windows/Fonts/georgiab.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf")
SANS = ("C:/Windows/Fonts/segoeuil.ttf", "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _font(paths: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont:
    for path in paths:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise RuntimeError("nenhuma fonte encontrada; defina TITLE_FONT no .env")


def _wrap(title: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for word in title.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and font.getlength(candidate) <= width:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines


def make_thumbnail(cover: Path, title: str, channel: str, out: Path) -> None:
    image = Image.open(cover).convert("RGB").resize(SIZE, Image.LANCZOS)
    custom = os.environ.get("TITLE_FONT", "").strip()
    serif = (custom, *SERIF) if custom else SERIF
    for size in range(84, 35, -4):  # diminui até caber em duas linhas
        font = _font(serif, size)
        lines = _wrap(title.upper(), font, 1100)
        if len(lines) <= 2 and all(font.getlength(line) <= 1100 for line in lines):
            break
    small = _font(SANS, 26)
    texts = [(SIZE[0] / 2, 40 + i * size * 1.1, line, font, CREAM) for i, line in enumerate(lines)]
    spaced = "  ".join(" ".join(word) for word in channel.upper().split())
    texts.append((SIZE[0] / 2, 52 + len(lines) * size * 1.1, spaced, small, GOLD))
    shadow = Image.new("L", SIZE, 0)
    for x, y, text, used, _ in texts:
        ImageDraw.Draw(shadow).text((x, y), text, font=used, fill=200, anchor="ma")
    image.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(8)))
    draw = ImageDraw.Draw(image)
    for x, y, text, used, color in texts:
        draw.text((x, y), text, font=used, fill=color, anchor="ma")
    image.save(out, quality=90)
