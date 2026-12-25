# Mix: junta vídeos completos (16:9) num vídeo longo, com um capítulo por música, e põe na fila do YouTube.
import argparse
import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from engine import mix_video, publish
from engine.locks import file_lock
from engine.names import clean_name

ROOT = publish.ROOT
OUTPUT = ROOT / "output"
MIX_DIR = OUTPUT / "mix"
MAX_SONGS = 12
MIN_SONGS = 3  # o YouTube só cria capítulos com três ou mais


def _read(name: str) -> set[str] | None:
    """Lista de músicas gravada na pasta do mix; None se o arquivo ainda não existe."""
    path = MIX_DIR / name
    if not path.exists():
        return None
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as error:  # tratar como vazio repetiria músicas já publicadas
        raise RuntimeError(f"o arquivo {path} está estragado: apague-o só se aceitar repetir músicas num mix") from error


def _write(name: str, slugs: set[str]) -> None:
    MIX_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MIX_DIR / f"{name}.tmp"
    tmp.write_text(json.dumps(sorted(slugs)), encoding="utf-8")
    os.replace(tmp, MIX_DIR / name)


def used() -> set[str]:
    """Músicas que já entraram em algum mix."""
    return _read("mix.json") or set()


def drive_names() -> dict[str, str] | None:
    """Nome com acentos de cada música do Drive, pela forma curta. None se o Drive não é usado."""
    inbox = os.environ.get("DRIVE_INPUT_DIR", "").strip()
    if not inbox:
        return None
    if not Path(inbox).is_dir():  # sem ele, vídeos de teste do site entrariam no mix
        raise RuntimeError("a pasta do Google Drive (DRIVE_INPUT_DIR) não foi encontrada: abra o Google Drive e tente de novo")
    return {clean_name(folder.name): folder.name for folder in Path(inbox).iterdir() if folder.is_dir()}


def _videos() -> list[tuple[str, Path]]:
    """(nome curto, vídeo) de todos os vídeos completos no disco, o mais novo primeiro."""
    videos = sorted(OUTPUT.glob("*/para-postar/*-16x9.mp4"), key=lambda path: path.stat().st_mtime, reverse=True)
    return [(video.parent.parent.name.rsplit("-", 1)[0], video) for video in videos]  # tira o código da pasta


def songs() -> list[tuple[str, Path]]:
    """(nome curto, vídeo) de cada música com vídeo completo, a mais nova primeiro."""
    known = drive_names()
    found: dict[str, Path] = {}
    for slug, video in _videos():
        if slug in found or (known is not None and slug not in known):
            continue
        if mix_video.probe(video) is None:
            print(f"aviso: o vídeo de {slug} não pôde ser lido e ficou de fora; gere essa música de novo")
            continue
        found[slug] = video
    return list(found.items())


def title_of(slug: str) -> str:
    return (drive_names() or {}).get(slug) or slug.replace("-", " ").title()


def make(chosen: list[tuple[str, Path]]) -> Path:
    """Monta o vídeo, coloca na fila do YouTube e marca as músicas como usadas."""
    MIX_DIR.mkdir(parents=True, exist_ok=True)
    target = MIX_DIR / f"mix-{datetime.now():%Y%m%d-%H%M%S-%f}.mp4"
    titles = [title_of(slug) for slug, _ in chosen]
    infos = [mix_video.probe(video) for _, video in chosen]
    starts = [int(sum(info.duration for info in infos[:index])) for index in range(len(infos))]
    marked = used() | {slug for slug, _ in chosen}  # lê antes: arquivo estragado para aqui, sem enfileirar nada
    mix_video.join([video for _, video in chosen], target, mix_video.can_copy(infos))
    publish.add_mix(target, titles, starts)
    _write("mix.json", marked)
    return target


def _lock():
    return file_lock(MIX_DIR / "mix.lock", timeout=0)


def auto(current: str | None = None) -> Path | None:
    """Com MIX_AUTO=N no .env, faz um mix sempre que houver N músicas novas. Na primeira vez, as que já
    existiam (menos `current`, a que acabou de ficar pronta) ficam de fora: continuam disponíveis no mix.bat."""
    value = os.environ.get("MIX_AUTO", "").strip()
    if not value.isdigit() or int(value) <= 0:
        return None
    size = min(max(int(value), MIN_SONGS), MAX_SONGS)
    with _lock() as free:
        if not free:  # outro mix em andamento: a próxima música pronta tenta de novo
            return None
        old = _read("antigas.json")
        if old is None:  # sem filtros: música fora do Drive hoje continua sendo antiga quando voltar
            old = {slug for slug, _ in _videos() if slug != current}
            _write("antigas.json", old)
        skip = used() | old
        new = [song for song in songs() if song[0] not in skip]
        return make(new[::-1][:size]) if len(new) >= size else None


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Junta os vídeos completos num mix.")
    parser.add_argument("--max", type=int, default=MAX_SONGS, help=f"máximo de músicas ({MIN_SONGS} a {MAX_SONGS})")
    parser.add_argument("--repetir", action="store_true", help="aceita músicas que já entraram em outro mix")
    parser.add_argument("--simular", action="store_true", help="só mostra as músicas que entrariam")
    args = parser.parse_args(argv)
    limit = min(max(args.max, MIN_SONGS), MAX_SONGS)
    try:
        with _lock() as free:
            if not free:
                print("Já há um mix sendo montado; espere terminar.")
                return 0
            available, done = songs(), used()
            new = [song for song in available if song[0] not in done]
            if args.repetir:  # as que ainda não entraram em mix vêm primeiro
                new = sorted(available, key=lambda song: song[0] in done)
            chosen = new[:limit]
            if len(chosen) < MIN_SONGS:
                again = "" if args.repetir else " nova(s). Para repetir as antigas de propósito: mix.bat --repetir"
                print(f"Não montei o mix: ele precisa de pelo menos {MIN_SONGS} músicas e há {len(chosen)}{again}.")
                return 1
            for number, (slug, _) in enumerate(chosen, 1):
                print(f"{number}. {title_of(slug)}")
            if args.simular:
                return 0
            print(f"Mix pronto: {make(chosen)}")
        if publish.auto_enabled():
            publish.publish_pending()
        else:
            print("Para enviar ao YouTube, rode publicar.bat.")
    except publish.Busy as busy:  # o programa aberto já está enviando e leva o mix junto
        print(busy)
    except Exception as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
