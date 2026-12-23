# Parser da letra: versos e marcadores de seção.
import re
import unicodedata
from pathlib import Path

# chaves sem acento e em minúsculas: "Refrão", "REFRAO" e "refrao" são o mesmo marcador
SECTION_BY_MARKER = {
    "verso": "verse",
    "verse": "verse",
    "estrofe": "verse",
    "refrao": "chorus",
    "chorus": "chorus",
    "coro": "chorus",
    "ponte": "bridge",
    "bridge": "bridge",
    "intro": "intro",
    "instrumental": "intro",
    "outro": "outro",
    "pre-chorus": "verse",
    "pre-refrao": "verse",
    "final chorus": "chorus",
}
MARKER = re.compile(r"\[(.*)\]\s*:?")
REPEAT = re.compile(r"\(\s*(x\s*\d+|\d+\s*x)\s*\)|\b(x\s*\d+|\d+\s*x)\b|:")  # "(2x)", "x2", "2x" e ":"
# só estas palavras podem acompanhar "refrão", "verso" ou "ponte": "Antes do Refrão" não é um refrão
QUALIFIERS = {"final", "ultimo", "ultima", "primeiro", "segundo", "terceiro", "principal", "repete", "repetir", "bis", "do"}
WORDS = (("chorus", ("refrao", "chorus", "coro")), ("bridge", ("ponte", "bridge")), ("verse", ("verso", "verse", "estrofe")))


def marker_name(text: str) -> str:
    """Nome do marcador sem acento, em minúsculas e sem o número ("Verse 1" vira "verse")."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s*\d+$", "", REPEAT.sub(" ", plain.lower()).strip())


def section_of(marker: str) -> str | None:
    """Seção do marcador; None se não for conhecido. "Refrão Final" e "Último Refrão" são refrão."""
    name = marker_name(marker)
    name = re.sub(r"\([^)]*\)", " ", name).strip()  # entre colchetes, "(suave)" é só uma anotação
    if name in SECTION_BY_MARKER:
        return SECTION_BY_MARKER[name]
    words = re.split(r"[\s-]+", name)
    if "pre" in words:
        return "verse"
    return next((section for section, keys in WORDS
                 if any(key in words for key in keys) and all(w in keys or w in QUALIFIERS or w.isdigit() for w in words)), None)


def _marker(line: str) -> str | None:
    """Nome do marcador em linha própria: "[...]" ou um nome conhecido seguido de ":" ("Refrão:")."""
    found = MARKER.fullmatch(line)
    if found:
        return found.group(1)
    if line.endswith(":") and marker_name(line) in SECTION_BY_MARKER:  # só o nome exato, para não engolir verso
        return line
    return None


def parse_lyrics(text: str) -> list[dict]:
    """Devolve os versos com a seção de cada um. Marcadores em linha própria viram seção."""
    lines: list[dict] = []
    section = "verse"
    for raw in text.lstrip("﻿").splitlines():  # BOM do Windows quebraria o primeiro marcador
        line = raw.strip()
        if not line:
            continue
        marker = _marker(line)
        if marker is not None:
            section = section_of(marker) or "other"
            continue
        lines.append({"text": line, "section": section})
    return lines


def unknown_markers(text: str) -> list[str]:
    """Marcadores em linha própria que o parser não conhece (eles viram seção 'other')."""
    names = (_marker(raw.strip()) for raw in text.lstrip("﻿").splitlines())
    return [name for name in names if name is not None and section_of(name) is None]


def read_lyrics_file(path: Path) -> str:
    """Letra do arquivo, já validada: UTF-8 e com ao menos um verso. Levanta ValueError com a razão."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"não consegui ler a letra: {error}") from error
    if not parse_lyrics(text):
        raise ValueError("a letra não tem versos (só linhas vazias ou marcadores)")
    return text


def flat_text(lines: list[dict]) -> str:
    """Junta os versos em um texto só, um verso por linha, para o alinhador."""
    return "\n".join(line["text"] for line in lines)
