# Coletânea: músicas escolhidas, em ordem, sobre cenas calmas em loop. Não envia nada ao YouTube.
import argparse
import re
import tempfile
from datetime import datetime
from pathlib import Path

from engine import coletanea_video as video
from engine.youtube_text import clock

FOLDER = Path(__file__).resolve().parents[1] / "coletanea"
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".mp4"}  # .mp4: vídeo baixado do YouTube Studio
SCENES = {".mp4", ".mov", ".webm", *video.IMAGES}
NUMBER = re.compile(r"^\s*(\d+)\s*[-_.)]*\s*")
MIN_SONG = 20  # segundos: menos que isso não comporta as passagens


def files(folder: Path, kinds: set[str]) -> list[Path]:
    """Arquivos na ordem do número do começo do nome; os sem número vão para o fim, em ordem alfabética."""
    def order(path: Path) -> tuple:
        number = NUMBER.match(path.stem)
        return (0, int(number[1]), path.name.lower()) if number else (1, 0, path.name.lower())
    found = (path for path in folder.iterdir() if path.suffix.lower() in kinds and not path.name.startswith("."))
    return sorted(found, key=order)


def title_of(path: Path) -> str:
    """ "03 - Tua Presença.mp3" vira "Tua Presença"."""
    return NUMBER.sub("", path.stem).strip() or path.stem


def song_starts(durations: list[float]) -> list[float]:
    """Hora em que cada música começa, descontando as passagens."""
    return [sum(durations[:index]) - video.SONG_FADE * index for index in range(len(durations))]


def make(songs: list[Path], scenes: list[Path], out: Path) -> Path:
    print("Medindo o volume das músicas...")
    measured = [video.measure(song) for song in songs]
    durations = [duration for duration, _ in measured]
    for song, duration in zip(songs, durations):
        if duration < MIN_SONG:
            raise RuntimeError(f"a música {song.name} é curta demais ({duration:.0f} s)")
    starts = song_starts(durations)
    total = starts[-1] + durations[-1]
    chapters = "\n".join(f"{clock(round(start))} {title_of(song)}" for start, song in zip(starts, songs))
    print(f"{chapters}\nDuração total: {clock(round(total))}")
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"coletanea-{datetime.now():%Y%m%d-%H%M%S}.mp4"
    with tempfile.TemporaryDirectory(dir=out, prefix="montando-") as name:
        work, clips = Path(name), []
        for index, scene in enumerate(scenes):
            print(f"Preparando a cena {index + 1} de {len(scenes)}: {scene.name}")
            clip = work / f"cena-{index:02d}.mp4"
            clips.append((clip, video.prepare_scene(scene, clip)))
        print("Juntando tudo. Pode levar alguns minutos...")
        listing = video.background(clips, video.scene_starts(starts, total, len(scenes)), total, work)
        video.finish(songs, [level for _, level in measured], listing, total, target)
    target.with_suffix(".txt").write_text(chapters + "\n", encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monta um vídeo longo com músicas em ordem e cenas em loop.")
    parser.add_argument("--pasta", type=Path, default=FOLDER, help="pasta com as subpastas musicas e cenas")
    parser.add_argument("--simular", action="store_true", help="só mostra a ordem das músicas e das cenas")
    args = parser.parse_args(argv)
    music, views = args.pasta / "musicas", args.pasta / "cenas"
    try:
        for folder in (music, views):
            folder.mkdir(parents=True, exist_ok=True)
        songs, scenes = files(music, AUDIO), files(views, SCENES)
        if len(songs) < 2 or not scenes:
            print(f"Coloque os arquivos nas pastas e rode de novo:\n- músicas (2 ou mais): {music}\n"
                  f"- cenas, clipes ou imagens (1 ou mais): {views}\n"
                  "Comece cada nome com um número, para definir a ordem. Exemplo: 01 Teu Redil de Paz.mp3")
            return 1
        print("Músicas:", *(f"{number}. {title_of(song)}" for number, song in enumerate(songs, 1)), sep="\n")
        print("Cenas:", *(f"{number}. {scene.name}" for number, scene in enumerate(scenes, 1)), sep="\n")
        if args.simular:
            return 0
        target = make(songs, scenes, args.pasta / "pronto")
        print(f"Vídeo pronto: {target}\nLista de minutos para a descrição: {target.with_suffix('.txt')}\n"
              "Nada foi enviado ao YouTube. Assista antes de publicar.")
    except (OSError, RuntimeError) as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
