# Roda a pipeline (ou a transcrição) de um job num subprocess e lê o progresso do stdout.
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from engine import image
from engine.pipeline import ROOT
from web.launcher.windows import kill_tree

if TYPE_CHECKING:
    from web.job import Job

JOB_TIMEOUT = 60 * 60  # segundos; shortcut: 60 min por job, subir se um render real passar disso
CROP_TIMEOUT = 30 * 60  # segundos para cortar o vídeo de fundo
# caminho do PC (absoluto com \ ou /, ou relativo com \): não vai para o navegador; "1/2" não é caminho
PATH_IN_TEXT = re.compile(r"(?<![\w.])(?:[A-Za-z]:)?(?:[\\/]\S*|[\w.-]+(?:\\[\w.-]+)+\S*)")


def hide_paths(text: str) -> str:
    for root in (str(ROOT), str(Path.home())):  # a pasta do projeto e a casa do usuário saem inteiras, com espaços
        text = text.replace(root, "<caminho>")
    return PATH_IN_TEXT.sub("<caminho>", text)


def _own_group() -> dict:
    """Grupo próprio: cancelar ou estourar o tempo mata o processo e os filhos, como o launcher faz."""
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}


def prepare_background(job: "Job") -> None:
    """Corta o vídeo enviado no formato do job (no Full, cada formato tem o seu corte)."""
    job.stage = "Preparando o vídeo de fundo"
    target = job.folder / f"fundo-{job.format}.mp4"
    def keep(process: subprocess.Popen) -> None:
        job.process = process  # o botão Cancelar mata este processo
        if job.cancelled:
            kill_tree(process)

    image.crop_video(job.source_video, target, *image.SIZES[job.format], timeout=CROP_TIMEOUT, started=keep, **_own_group())
    job.background_image = target


def run_pipeline(job: "Job") -> int:
    if job.cancelled:  # cancelado antes de começar (ainda na fila)
        return 1
    command = [sys.executable, "-m", "engine.pipeline", "--audio", str(job.audio),
               "--lyrics", str(job.lyrics), "--style", job.style, "--background", job.background,
               "--format", job.format, "--export"]  # o pacote para postar usa a cópia exportada
    if job.clip:
        command += ["--clip", f"{job.clip[0]}:{job.clip[1]}"]
    if job.cuts:
        command += ["--cuts", str(job.cuts)]
    if (job.draft or {}).get("title"):  # título da IA (letra gerada); sem ele, o motor usa o nome do MP3
        command += ["--title", job.draft["title"]]
    if job.background in ("image", "video"):  # o vídeo cortado no envio também chega ao motor como fundo
        command += ["--background-image", str(job.background_image)]
    if job.kind == "letra":  # transcrição: troca o comando; as opções de vídeo acima não se aplicam
        command = [sys.executable, "-m", "engine.transcribe", "--audio", str(job.audio), "--out", str(job.transcript), "--force"]
    # no Windows o filho escreve em cp1252 por padrão; forçamos UTF-8 para o texto com acento não quebrar a leitura
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace", **_own_group(),
                               env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
    job.process = process
    if job.cancelled:  # o cancelamento chegou enquanto o processo estava subindo
        kill_tree(process)
    timer = threading.Timer(JOB_TIMEOUT, kill_tree, [process])  # render travado não pode prender a fila para sempre
    timer.start()
    try:
        for line in process.stdout:
            job.read_line(line.rstrip("\r\n"))
        return process.wait()
    finally:
        timer.cancel()
