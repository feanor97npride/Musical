# Ordem automática da coletânea: músicas pela lista do ordem.txt, cenas da mais clara para a mais escura.
import re
from pathlib import Path

from engine import coletanea_video as video
from engine.songbook import title_key

AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".mp4"}  # .mp4: vídeo baixado do YouTube Studio
SCENES = {".mp4", ".mov", ".webm", *video.IMAGES}
NUMBER = re.compile(r"^\s*(\d{1,2})(\s*[-_.)]+\s*|\s+)")  # quem quiser ainda pode numerar: o número vale mais
CALM = ("Teu Redil de Paz", "Meu Refúgio", "Tua Presença", "Onde a Dor se Desfaz", "Deus Proverá",
        "Novo Dia Vai Chegar", "Amor Que Me Encontrou", "O Deserto Vai Florir", "Pão de Cada Dia",
        "A Esperança Que Me Guia", "Graça que me alcança", "O Altar em Cada Janela", "A Luz de Deus vai Brilhar",
        "Depois da Noite Vem o Sol", "Sopro de Vida", "Ainda Há Luz")


def order_list(path: Path) -> list[str]:
    """Títulos do ordem.txt, um por linha. Na primeira vez ele nasce com a lista de louvores calmos."""
    if not path.exists():
        path.write_text("\n".join(CALM) + "\n", encoding="utf-8")
    return [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if title_key(line)]


def _name(path: Path) -> str:
    """Nome da música: o do arquivo ou, nas pastas feitas pelo gerador (musica.mp3), o da pasta."""
    name = path.parent.name if path.stem.lower() == "musica" else path.stem
    return name.replace("_", " ")


def _place(path: Path, titles: list[str]) -> int | None:
    """Posição na lista do título que aparece no nome do arquivo. Se couber mais de um, vale o mais comprido."""
    name = f" {title_key(_name(path))} "
    found = [index for index, title in enumerate(titles) if f" {title_key(title)} " in name]
    return max(found, key=lambda index: len(titles[index])) if found else None


def title_of(path: Path, order: Path) -> str:
    """O título como está na lista; fora dela, o nome do arquivo sem o número."""
    titles = order_list(order)
    place = _place(path, titles)
    return titles[place] if place is not None else NUMBER.sub("", _name(path)).strip() or _name(path)


def in_order(folder: Path, order: Path) -> list[Path]:
    """Primeiro as numeradas à mão, depois as da lista, na ordem dela, e no fim as outras, em ordem alfabética."""
    titles = order_list(order)
    found = [path for path in [*folder.iterdir(), *folder.glob("*/musica.mp3")]
             if path.is_file() and path.suffix.lower() in AUDIO and not path.name.startswith(".")]

    def key(path: Path) -> tuple:
        number, place = NUMBER.match(_name(path)), _place(path, titles)
        name = title_key(_name(path))
        if number:
            return 0, int(number[1]), name
        return (1, place, name) if place is not None else (2, 0, name)
    kept, seen = [], set()
    for path in sorted(found, key=key):
        title = title_key(title_of(path, order))
        if title in seen:
            print(f"aviso: {path.name} é uma música repetida e ficou de fora")
            continue
        seen.add(title)
        kept.append(path)
    return kept


def scenes_in_order(folder: Path) -> list[Path]:
    """Primeiro as numeradas à mão; as outras, da mais clara para a mais escura, como uma noite chegando."""
    found = [path for path in folder.iterdir() if path.suffix.lower() in SCENES and not path.name.startswith(".")]

    def key(path: Path) -> tuple:
        number = NUMBER.match(path.stem)
        return (0, int(number[1]), path.name) if number else (1, -video.brightness(path), path.name)
    return sorted(found, key=key)
