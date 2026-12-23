# Leitura da pasta de entrada do Drive: quais subpastas são músicas e se mudaram.
from pathlib import Path

from web.library import IMAGE_SUFFIXES, lone_mp3, song_files


def song_paths(folder: Path) -> list[Path] | None:
    """Arquivos que definem a música: MP3, TXT (se houver) e a primeira imagem. None se a pasta não é uma música válida."""
    files = song_files(folder)
    if files is not None:
        return [path for path in files if path is not None]
    mp3 = lone_mp3(folder)  # sem TXT: a letra vem da transcrição
    if mp3 is None:
        return None
    images = sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    return [mp3, *images[:1]]


def vertical_image(folder: Path) -> Path | None:
    """Imagem 9:16 opcional (nome terminado em "9x16"), usada no vídeo vertical no lugar da primeira."""
    return next((path for path in sorted(folder.iterdir())
                 if path.suffix.lower() in IMAGE_SUFFIXES and path.stem.lower().endswith("9x16")), None)


def file_part(path: Path) -> str:
    stat = path.stat()
    return f"{path.name}:{stat.st_size}:{int(stat.st_mtime)}"


def signature(folder: Path) -> str | None:
    """Nome, tamanho e data de cada arquivo da música. None se a pasta não é uma música válida ou há arquivo vazio."""
    files = song_paths(folder)
    if files is None:
        return None
    tall = vertical_image(folder)
    if tall and tall not in files:
        files = [*files, tall]
    parts = []
    for path in files:
        if path.stat().st_size == 0:  # o Drive ainda está gravando o arquivo
            return None
        parts.append(file_part(path))
    return "|".join(parts)


def current(root: Path) -> dict[str, str]:
    """Assinatura de cada música válida da pasta de entrada."""
    found = {folder.name: signature(folder) for folder in sorted(root.iterdir()) if folder.is_dir()}
    return {name: sig for name, sig in found.items() if sig}
