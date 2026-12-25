# CLI de ponta a ponta: MP3 + letra → output/<slug>/video-<variante>.mp4, com cache por etapa.
import argparse
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from engine import align, held, image, separate, sync_check, theme
from engine.audio import beats, duration
from engine.cuts import plan_cuts
from engine.cover import export_with_cover
from engine.lyrics import read_lyrics_file, unknown_markers
from engine.names import make_slug, variant_name
from engine.props import BACKGROUNDS, SUBTITLE_STYLES, build_props, parse_clip, shift_song
from engine.render import render_all
from engine.separate import voice_dir
from engine.schema import write_song
from engine.steps import StepError, run_step

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"


@dataclass
class Job:
    args: argparse.Namespace
    lyrics: str
    out: Path
    new_props: str = ""  # props da rodada atual; só vira props-<variante>.json depois que o render termina

    @property
    def song(self) -> Path:
        return self.out / "song.json"

    @property
    def variant(self) -> str:
        return variant_name(self.args.style, self.args.background, self.args.clip, self.args.format)

    @property
    def props(self) -> Path:
        return self.out / f"props-{self.variant}.json"

    @property
    def video(self) -> Path:
        return self.out / f"video-{self.variant}.mp4"


def _separate(job: Job) -> str | None:
    if job.args.no_separate:
        return "desligado (--no-separate)"
    voice = voice_dir(job.args.audio)  # cache por áudio: outra letra da mesma música não refaz o Demucs
    if (voice / "vocals.wav").exists() and not job.args.force:
        return "pulado (cache)"
    separate.separate_vocals(job.args.audio, voice, force=job.args.force)
    return None


def _align(job: Job) -> str | None:
    params = {"model": job.args.model, "language": job.args.language, "separate": not job.args.no_separate}
    if not job.args.force and align.is_cached(job.out, params):
        note = held.repair(job.song, separate.voice_dir(job.args.audio) / "vocals.wav") if params["separate"] else None
        return note or "pulado (cache)"  # corrige músicas alinhadas antes da correção da última palavra
    song = align.align(job.args.audio, job.lyrics, job.args.language, job.args.model, params["separate"])
    write_song(job.song, song.to_dict())
    sync_check.save_warning(job.out, song.warning)
    (job.out / "align.json").write_text(json.dumps(params), encoding="utf-8")
    return None


def _beats(job: Job) -> str | None:
    song = json.loads(job.song.read_text(encoding="utf-8"))
    if song["audio"].get("beats") is not None and not job.args.force:
        return "pulado (cache)"
    song["audio"]["beats"] = beats(job.args.audio)
    write_song(job.song, song)
    return None


def _theme(job: Job) -> str | None:
    if job.args.skip_theme:
        return "desligado (--skip-theme)"
    return theme.apply_to_song(job.song, job.args.force)


def _props(job: Job) -> str | None:
    if job.args.background == "video":  # o vídeo já foi cortado no envio (web/video_in.py + engine/image.crop_video)
        background = job.args.background_image
    else:
        background = image.ensure_background(job.out, job.args.background_image, job.args.force, job.args.format) if job.args.background == "image" else None
    title = getattr(job.args, "title", None) or job.args.audio.stem.replace("_", " ").strip()  # sem título, o nome do MP3
    props = build_props(job.song, job.args.audio, job.args.style, job.args.background, job.args.clip, background_image=background, fmt=job.args.format, title=title, offset=getattr(job.args, "offset", 0.0))
    job.new_props = json.dumps(props, ensure_ascii=False, indent=2)
    return None


def _cut_jobs(job: Job) -> list[Job]:
    """Um job por corte: mesmo estilo e fundo, cada um com o clip do seu trecho."""
    song = json.loads(job.song.read_text(encoding="utf-8"))
    shift_song(song, getattr(job.args, "offset", 0.0))  # os cortes são planejados nos mesmos tempos da legenda
    return [Job(argparse.Namespace(**{**vars(job.args), "clip": clip}), job.lyrics, job.out)
            for clip in plan_cuts(song, job.args.cuts)]


def _props_all(jobs: list[Job]) -> str | None:
    for item in jobs:
        _props(item)
    return None


def run(args: argparse.Namespace) -> int:
    began = time.monotonic()
    try:
        lyrics = read_lyrics_file(args.lyrics)  # recusa letra ruim antes da separação, que é a etapa cara
    except ValueError as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1
    for name in unknown_markers(lyrics):
        print(f"aviso: marcador [{name}] não reconhecido; esse trecho vira 'outro'")
    if args.clip is not None and args.clip[1] > duration(args.audio):  # antes da separação: o erro sai em segundos
        print(f"erro: --clip termina depois do fim da música ({duration(args.audio):.1f} s)", file=sys.stderr)
        return 1
    job = Job(args, lyrics, OUTPUT / make_slug(args.audio, lyrics))
    job.out.mkdir(parents=True, exist_ok=True)
    print(f"pasta: {job.out}")
    jobs: list[Job] = []  # preenchido no passo 5, quando o song.json já existe

    def _plan_and_props() -> str | None:
        jobs[:] = _cut_jobs(job) if args.cuts else [job]
        return _props_all(jobs)

    try:
        run_step(1, "Separando vocais", lambda: _separate(job))
        run_step(2, "Alinhando letra", lambda: _align(job))
        sync_check.show_warning(job.out)
        run_step(3, "Achando batidas", lambda: _beats(job))
        run_step(4, "Gerando tema", lambda: _theme(job))
        theme.show_warning(job.song, job.args.skip_theme)
        run_step(5, "Preparando imagem e montando props" if args.background == "image" else "Montando props", _plan_and_props)
        label = "Renderizando vídeo" if len(jobs) == 1 else f"Renderizando {len(jobs)} cortes"
        run_step(6, label, lambda: render_all(jobs))
        for item in jobs:
            print(f"vídeo: {item.video}")  # antes da exportação: um erro nela não esconde onde está o vídeo
        run_step(7, "Exportando para postar", lambda: export_with_cover(args, [(item.video, item.variant, item.props, item.args.clip) for item in jobs]))
    except StepError as error:
        print(f"erro: {error}", file=sys.stderr)
        return 1
    print(f"tempo total: {time.monotonic() - began:.0f} s")
    return 0


def build_options() -> argparse.ArgumentParser:
    """Opções que valem para cada música (sem o áudio e a letra). O lote reaproveita esta lista."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--style", default="karaoke", choices=sorted(SUBTITLE_STYLES), help="highlight, oneword ou karaoke")
    parser.add_argument("--background", default="gradient", choices=sorted(BACKGROUNDS), help="gradient (animado), solid, aurora, aurora-gl, sunrise, image (imagem enviada) ou video (vídeo enviado, sem som)")
    parser.add_argument("--background-image", type=Path, default=None, help="imagem JPG/PNG para o fundo image, ou vídeo MP4 cortado para o fundo video")
    parser.add_argument("--format", default="vertical", choices=["vertical", "horizontal"], help="vertical 9:16 (Shorts, TikTok) ou horizontal 16:9 (YouTube)")
    parser.add_argument("--clip", type=parse_clip, default=None, help="início:fim em segundos, ex.: 30:75")
    parser.add_argument("--offset", type=float, default=0.0, help="segundos somados à legenda: 0.3 atrasa, -0.3 adianta")
    parser.add_argument("--cuts", type=float, default=None, help="um vídeo por corte de cerca de N segundos, ex.: 30")
    parser.add_argument("--export", action="store_true", help="também gera uma cópia pronta para postar em para-postar/")
    parser.add_argument("--no-separate", action="store_true", help="não separar vocais com Demucs")
    parser.add_argument("--skip-theme", action="store_true", help="não chamar a Claude API")
    parser.add_argument("--force", action="store_true", help="refazer todas as etapas")
    parser.add_argument("--model", default=os.getenv("WHISPER_MODEL", "small"))
    parser.add_argument("--language", default="pt")
    return parser


def check_options(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.cuts is not None and args.cuts <= 0:
        parser.error("--cuts precisa ser maior que zero")
    if args.cuts is not None and args.clip is not None:
        parser.error("use --clip ou --cuts, não os dois")
    if args.clip is not None and not 0 <= args.clip[0] < args.clip[1]:
        parser.error("--clip precisa de 0 ≤ início < fim")
    if args.export and shutil.which("ffmpeg") is None: parser.error("--export precisa do ffmpeg no PATH")


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Gera o vídeo a partir de MP3 + letra", parents=[build_options()])
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--lyrics", type=Path, required=True)
    parser.add_argument("--title", default=None, help="título mostrado no começo do vídeo e na capa (padrão: nome do MP3)")
    args = parser.parse_args(argv)
    check_options(parser, args)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
