# Lê o .docx de letras e escolhe as próximas músicas (livres e sem título repetido).
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import docx

TITLE = re.compile(r"^(?P<done>done\s+)?T[ÍI]TULO\s*:\s*(?P<name>.+)$", re.I)
SECTION = re.compile(
    r"^\[?(?P<name>estrofe|verso|pr[ée]-refr[ãa]o|refr[ãa]o final|refr[ãa]o|ponte|final|intro|outro|coro)"
    r"\s*\d*\s*(\([^)]*\)|,[^:\]]*)?\s*:?\]?$", re.I)
TAGS = {"estrofe": "Verse", "verso": "Verse", "pre-refrao": "Pre-Chorus", "refrao": "Chorus",
        "refrao final": "Chorus", "ponte": "Bridge", "final": "Outro", "intro": "Intro",
        "outro": "Outro", "coro": "Chorus"}
META = re.compile(r"^(TEMA|Tom|Data/hora)\s*:\s*(.*)$", re.I)
NOISE = re.compile(r"^(=+|\d{2}/\d{2}/\d{4}.*)$")


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().strip()


def title_key(title: str) -> str:
    """Título sem acento, pontuação e maiúsculas: "Túmulo Vazio!" e "tumulo vazio" são o mesmo."""
    return re.sub(r"[^a-z0-9]+", " ", plain(title)).strip()


@dataclass
class Song:
    title: str
    done: bool
    theme: str = ""
    style: str = ""  # "Tom: G | Andamento: 72 bpm"
    lines: list[str] = field(default_factory=list)

    def lyrics_text(self) -> str:
        return "\n".join(self.lines).strip() + "\n"


def _add_line(song: Song, line: str) -> None:
    meta = META.match(line)
    if meta:
        if meta[1].lower() == "tema":
            song.theme = meta[2].strip()
        elif meta[1].lower() == "tom":
            song.style = line
        return
    section = SECTION.match(line)
    if section:
        if song.lines and song.lines[-1]:
            song.lines.append("")
        line = f"[{TAGS[plain(section['name'])]}]"
    song.lines.append(line)


def parse_docx(path: Path) -> list[Song]:
    songs: list[Song] = []
    for raw in docx.Document(str(path)).paragraphs:
        line = raw.text.strip()
        title = TITLE.match(line)
        if title:
            songs.append(Song(title["name"].strip(), bool(title["done"])))
        elif songs and line and not NOISE.match(line):
            _add_line(songs[-1], line)
        elif songs and not line and songs[-1].lines and songs[-1].lines[-1]:
            songs[-1].lines.append("")
    return songs


def eligible(songs: list[Song], used_titles: set[str]) -> list[Song]:
    """Letras livres e com título único, na ordem do documento. A primeira de cada título fica."""
    taken = {title_key(s.title) for s in songs if s.done} | used_titles
    picked: list[Song] = []
    for song in songs:
        key = title_key(song.title)
        if song.done or key in taken or not song.lines:
            continue
        taken.add(key)
        picked.append(song)
    return picked
