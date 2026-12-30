# Coletânea: músicas escolhidas, em ordem, sobre cenas calmas em loop. Não envia nada ao YouTube.
import argparse
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from engine import coletanea_video as video
from engine.coletanea_ordem import in_order, scenes_in_order, title_of
from engine.youtube_text import clock

FOLDER = Path(__file__).resolve().parents[1] / "coletanea"
MIN_SONG = 20  # segundos: menos que isso não comporta as passagens


def song_starts(durations: list[float]) -> list[float]:
    """Hora em que cada música começa, descontando as passagens."""
    return [sum(durations[:index]) - video.SONG_FADE * index for index in range(len(durations))]


def chapters_of(starts: list[float], titles: list[str]) -> str:
    """Lista de minutos para a descrição: uma linha por música."""
    return "\n".join(f"{clock(round(start))} {title}" for start, title in zip(starts, titles))


def make(songs: list[Path], titles: list[str], scenes: list[Path], out: Path) -> Path:
    print("Medindo o volume das músicas...")
    measured = [video.measure(song) for song in songs]
    durations = [duration for duration, _ in measured]
    for song, duration in zip(songs, durations):
        if duration < MIN_SONG:
            raise RuntimeError(f"a música {song.name} é curta demais ({duration:.0f} s)")
    starts = song_starts(durations)
    total = starts[-1] + durations[-1]
    chapters = chapters_of(starts, titles)
    print(f"{chapters}\nDuração total: {clock(round(total))}")
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"coletanea-{datetime.now():%Y%m%d-%H%M%S}.mp4"
    with tempfile.TemporaryDirectory(dir=out, prefix="montando-") as name:
        work = Path(name)
        print(f"Preparando {len(scenes)} cenas. As curtas ganham câmera lenta, e isso leva alguns minutos...")
        files = [work / f"cena-{index:02d}.mp4" for index in range(len(scenes))]
        with ThreadPoolExecutor(max_workers=3) as pool:
            clips = list(zip(files, pool.map(video.prepare_scene, scenes, files)))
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
        songs, scenes = in_order(music, args.pasta / "ordem.txt"), scenes_in_order(views)
        titles = [title_of(song, args.pasta / "ordem.txt") for song in songs]
        if len(songs) < 2 or not scenes:
            print(f"Coloque os arquivos nas pastas e rode de novo:\n- músicas (2 ou mais): {music}\n"
                  f"- cenas, clipes ou imagens (1 ou mais): {views}\n"
                  f"Não precisa numerar: a ordem das músicas está em {args.pasta / 'ordem.txt'},\n"
                  "e as cenas vão da mais clara para a mais escura.")
            return 1
        print("Músicas:", *(f"{number}. {title}" for number, title in enumerate(titles, 1)), sep="\n")
        print("Cenas:", *(f"{number}. {scene.name}" for number, scene in enumerate(scenes, 1)), sep="\n")
        if args.simular:
            return 0
        target = make(songs, titles, scenes, args.pasta / "pronto")
        print(f"Vídeo pronto: {target}\nLista de minutos para a descrição: {target.with_suffix('.txt')}\n"
              "Nada foi enviado ao YouTube. Assista antes de publicar.")
    except (OSError, RuntimeError) as error:
        print(f"Erro: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
