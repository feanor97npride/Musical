# Montagem da coletânea no ffmpeg: volume igual, passagens suaves e cenas em loop sem emenda.
import json
import re
import shutil
import subprocess
from pathlib import Path

FPS = 25
SIZE = (1920, 1080)
LOUDNESS = -18.0  # volume médio de todas as músicas, um pouco baixo de propósito: é para dormir
SONG_FADE = 3  # segundos em que uma música some e a outra entra
SCENE_FADE = 4  # segundos de passagem entre duas cenas
END_FADE = 8  # segundos do final em que a imagem e o som somem
BLEND = 1  # segundo do fim do clipe misturado com o começo, para o loop não dar pulo
SHORT = 7  # clipe com menos segundos que isto repete rápido demais e cansa: passa em câmera lenta
SLOW = 3  # quantas vezes o clipe curto fica mais lento
STILL = 8  # duração do clipe feito de uma imagem parada
IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
ENCODE = ["-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
          "-video_track_timescale", "12800"]


def _run(program: str, *args: str) -> subprocess.CompletedProcess:
    path = shutil.which(program)
    if not path:
        raise RuntimeError("não encontrei o FFmpeg neste computador: instale o FFmpeg e tente de novo")
    return subprocess.run([path, *args], capture_output=True, encoding="utf-8", errors="replace")


def _ffmpeg(*args: str) -> str:
    done = _run("ffmpeg", "-y", "-hide_banner", "-nostats", *args)
    if done.returncode:
        raise RuntimeError(f"o FFmpeg parou: {done.stderr.strip()[-400:]}")
    return done.stdout + done.stderr


def measure(song: Path) -> tuple[float, float]:
    """(duração real, volume médio em LUFS) da música. Lê o arquivo todo: a duração anotada no MP3 pode errar."""
    done = _run("ffmpeg", "-hide_banner", "-nostats", "-i", str(song), "-map", "0:a:0", "-af", "aresample=48000,ebur128",
                "-progress", "pipe:1", "-f", "null", "-")
    times = re.findall(r"out_time_us=(\d+)", done.stdout)
    levels = re.findall(r"I:\s+(-?[\d.]+) LUFS", done.stderr)
    if done.returncode or not times or not levels:
        raise RuntimeError(f"não consegui ler a música {song.name}")
    if float(levels[-1]) <= -69:
        raise RuntimeError(f"a música {song.name} está sem som")
    return int(times[-1]) / 1_000_000, float(levels[-1])


def brightness(scene: Path) -> float:
    """Claridade média do começo da cena, de 0 (preto) a 255 (branco)."""
    out = _ffmpeg("-i", str(scene), "-map", "0:v:0", "-frames:v", "10", "-vf",
                  "format=yuv420p,signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-")
    values = [float(value) for value in re.findall(r"YAVG=([\d.]+)", out)]
    if not values:
        raise RuntimeError(f"não consegui ler a cena {scene.name}")
    return sum(values) / len(values)


def _frames(video: Path) -> int:
    done = _run("ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                "stream=nb_read_packets", "-of", "json", str(video))
    try:
        return int(json.loads(done.stdout)["streams"][0]["nb_read_packets"])
    except (ValueError, KeyError, IndexError) as error:
        raise RuntimeError(f"não consegui ler a cena {video.name}") from error


def _seconds(video: Path) -> float:
    done = _run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video))
    try:
        return float(done.stdout)
    except ValueError as error:
        raise RuntimeError(f"não consegui ler a cena {video.name}") from error


def prepare_scene(scene: Path, target: Path) -> int:
    """Deixa a cena em 1920x1080, sem som e pronta para repetir. Devolve quantos quadros ela tem."""
    width, height = SIZE
    fit = (f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1,"
           f"fps={FPS},format=yuv420p")
    if scene.suffix.lower() in IMAGES:
        _ffmpeg("-loop", "1", "-framerate", str(FPS), "-t", str(STILL), "-i", str(scene), "-vf", fit, *ENCODE, str(target))
        return _frames(target)
    plain = target.with_name(f"base-{target.name}")
    slow = _seconds(scene) < SHORT
    if slow:  # desenha os quadros que faltam, para o movimento continuar liso
        fit = f"setpts={SLOW}*PTS,minterpolate=fps={FPS}:mi_mode=mci:mc_mode=obmc:me_mode=bilat:scd=none,{fit}"
    _ffmpeg("-i", str(scene), "-map", "0:v:0", "-vf", fit, *ENCODE, "-crf", "14", str(plain))
    count, blend = _frames(plain), BLEND * FPS * (SLOW if slow else 1)
    if count < 2.8 * blend:  # a câmera lenta perde alguns quadros no fim
        raise RuntimeError(f"a cena {scene.name} é curta demais: use um clipe de 3 segundos ou mais")
    # começa um pouco adiante e termina voltando a esse mesmo ponto
    graph = (f"[0:v]split[x][y];[x]trim=start_frame={blend},setpts=PTS-STARTPTS,fps={FPS}[a];"
             f"[y]trim=end_frame={blend},setpts=PTS-STARTPTS,fps={FPS}[b];"
             f"[a][b]xfade=duration={blend / FPS}:offset={(count - 2 * blend) / FPS}[v]")
    _ffmpeg("-i", str(plain), "-filter_complex", graph, "-map", "[v]", *ENCODE, str(target))
    plain.unlink()
    return _frames(target)


def scene_starts(starts: list[float], total: float, scenes: int) -> list[float]:
    """Hora em que cada cena entra: junto com uma música, ou em partes iguais se houver mais cenas que músicas."""
    if scenes > len(starts):
        return [total * index / scenes for index in range(scenes)]
    return [starts[index * len(starts) // scenes] for index in range(scenes)]


def _passage(clip: Path, following: tuple[Path, int] | None, rest: int, target: Path) -> None:
    """O pedaço final de uma cena: o que sobrou do loop mais a passagem para a próxima, ou o escurecer do fim."""
    if following is None:
        graph = f"[0:v]trim=end_frame={rest},setpts=PTS-STARTPTS,fade=t=out:st={rest / FPS - END_FADE}:d={END_FADE}[v]"
        _ffmpeg("-stream_loop", "-1", "-i", str(clip), "-filter_complex", graph, "-map", "[v]", *ENCODE, str(target))
        return
    after, size = following
    fade = SCENE_FADE * FPS
    skip = -fade % size  # a próxima cena chega ao fim da passagem exatamente no começo do seu loop
    graph = (f"[0:v]trim=end_frame={rest + fade},setpts=PTS-STARTPTS,fps={FPS}[a];"
             f"[1:v]trim=start_frame={skip}:end_frame={skip + fade},setpts=PTS-STARTPTS,fps={FPS}[b];"
             f"[a][b]xfade=duration={SCENE_FADE}:offset={rest / FPS}[v]")
    _ffmpeg("-stream_loop", "-1", "-i", str(clip), "-stream_loop", "-1", "-i", str(after), "-filter_complex", graph,
            "-map", "[v]", *ENCODE, str(target))


def background(clips: list[tuple[Path, int]], begins: list[float], total: float, work: Path) -> Path:
    """Lista de pedaços do fundo. Só as passagens são recodificadas; o resto do loop é copiado, o que é rápido."""
    fade, pieces = SCENE_FADE * FPS, []
    marks = [round(begin * FPS) for begin in begins] + [round(total * FPS)]
    for index, (clip, size) in enumerate(clips):
        last = index == len(clips) - 1
        length = marks[index + 1] - marks[index] - (fade if index else 0)  # a passagem de entrada já contou
        tail = END_FADE * FPS if last else 0
        if length < tail:
            raise RuntimeError("há cenas demais para a duração das músicas: tire algumas cenas")
        copies = (length - tail) // size
        end = work / f"passagem-{index:02d}.mp4"
        _passage(clip, None if last else clips[index + 1], length - copies * size, end)
        pieces += [clip] * copies + [end]
    listing = work / "fundo.txt"
    paths = (piece.resolve().as_posix().replace("'", "'\\''") for piece in pieces)
    listing.write_text("\n".join(f"file '{path}'" for path in paths), encoding="utf-8")
    return listing


def finish(songs: list[Path], levels: list[float], listing: Path, total: float, target: Path) -> None:
    """Junta as músicas com o fundo. Sai com nome provisório, para um arquivo pela metade não parecer pronto."""
    inputs, chains = ["-f", "concat", "-safe", "0", "-i", str(listing)], []
    for index, (song, level) in enumerate(zip(songs, levels)):
        inputs += ["-i", str(song)]
        chains.append(f"[{index + 1}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                      f"volume={LOUDNESS - level:.2f}dB,alimiter=limit=0.84:level=disabled[s{index}]")
    current = "s0"
    for index in range(1, len(songs)):
        chains.append(f"[{current}][s{index}]acrossfade=d={SONG_FADE}[m{index}]")
        current = f"m{index}"
    chains.append(f"[{current}]afade=t=out:st={total - END_FADE:.3f}:d={END_FADE}[som]")
    part = target.with_suffix(".tmp.mp4")
    try:
        _ffmpeg("-loglevel", "error", *inputs, "-filter_complex", ";".join(chains), "-map", "0:v", "-map", "[som]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(part))
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
