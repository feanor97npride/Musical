# Fila de jobs em memória: um por vez, cada um roda a pipeline num subprocess e lê o progresso do stdout.
import logging
import queue
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from engine.names import clean_name, make_slug, variant_name
from engine.pipeline import OUTPUT, ROOT
from web.job import Job
from web.runner import hide_paths, prepare_background, run_pipeline  # noqa: F401 (hide_paths é usado pelos testes por aqui)

UPLOADS = ROOT / "output" / "web"
logger = logging.getLogger(__name__)
MAX_AGE = 24 * 60 * 60  # segundos; shortcut: 24 h guardado no PC, subir se alguém precisar baixar depois
MAX_PENDING = 5  # shortcut: 5 envios esperando; subir se a fila recusar sem motivo


class QueueFull(Exception):
    """Fila cheia: a rota responde 429 e o usuário espera um envio terminar."""


class JobQueue:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._pending: queue.Queue[Job] = queue.Queue()
        self._worker: threading.Thread | None = None
        self.on_ready: Callable[[Job], None] | None = None  # gancho: chamado quando um job termina bem (entrega no Drive)

    def create(self, filename: str, audio: bytes, lyrics: str, style: str, background: str,
               clip: tuple[float, float] | None, cuts: int | None = None,
               image: tuple[bytes, str] | None = None, fmt: str = "vertical", draft: dict | None = None,
               library_name: str | None = None, kind: str = "video", source_video: Path | None = None) -> Job:
        self.check_room()
        job_id = uuid.uuid4().hex
        folder = UPLOADS / job_id
        folder.mkdir(parents=True)
        job = Job(job_id, folder, folder / f"{clean_name(Path(filename).stem)}.mp3", style, background, clip,
                  cuts=cuts, format=fmt, draft=draft, library_name=library_name, kind=kind)
        job.audio.write_bytes(audio)
        if image:  # a imagem fica na pasta do job, com a extensão que o usuário enviou
            job.background_image = folder / f"fundo{image[1]}"
            job.background_image.write_bytes(image[0])
        if source_video:  # MP4 com fundo "video": o original fica no job, e cada formato faz o seu corte
            job.source_video = folder / "video-original.mp4"
            shutil.copyfile(source_video, job.source_video)
        job.lyrics.write_text(lyrics, encoding="utf-8", newline="")  # no Windows, sem isso cada \n vira \r\n
        # lê o arquivo de volta: o navegador manda \r\n e o pipeline normaliza, o nome da pasta tem que bater
        slug = make_slug(job.audio, job.lyrics.read_text(encoding="utf-8"))
        job.video = OUTPUT / slug / f"video-{variant_name(style, background, clip, fmt)}.mp4"
        self.jobs[job_id] = job
        self._pending.put(job)
        return job

    def clone(self, job: Job, fmt: str, cuts: int | None) -> Job:
        """Outro formato da mesma música (preset full): copia MP3, letra e textos; o cache da pipeline é reaproveitado."""
        source = job.background_image_tiktok if fmt == "vertical" and job.background_image_tiktok else job.background_image
        if job.source_video:  # vídeo: copia o original, não o corte do outro formato
            source = None
        image = (source.read_bytes(), source.suffix) if source else None  # Full: 9:16 usa a imagem do TikTok
        job.finished = time.time()  # a limpeza não pode apagar a pasta enquanto ela é copiada
        return self.create(job.audio.name, job.audio.read_bytes(), job.lyrics.read_text(encoding="utf-8"),
                           job.style, job.background, None, cuts, image, fmt, job.draft, source_video=job.source_video)

    def create_letra(self, filename: str, audio: bytes) -> Job:
        """Job só de transcrição: guarda o MP3 e gera a letra; não há vídeo nem opções de render."""
        return self.create(filename, audio, "", "karaoke", "gradient", None, kind="letra")

    def check_room(self) -> None:
        """Apaga da memória e do disco os jobs terminados há mais de MAX_AGE; recusa envio com a fila cheia."""
        limite = time.time() - MAX_AGE
        for job_id, job in list(self.jobs.items()):
            if job.finished and job.finished < limite:
                del self.jobs[job_id]
                shutil.rmtree(job.folder, ignore_errors=True)  # a saída em output/ fica: é o cache das próximas gerações
        if sum(job.status == "queued" for job in self.jobs.values()) >= MAX_PENDING:  # cancelados não contam
            raise QueueFull("muitos envios na fila: espere um terminar e tente de novo")

    def start(self) -> None:
        for folder in UPLOADS.glob("*"):  # reinício: a memória começou vazia, então pasta antiga não tem dono
            if folder.is_dir() and time.time() - folder.stat().st_mtime > MAX_AGE:
                shutil.rmtree(folder, ignore_errors=True)
        if self._worker is None:  # uma thread só: um job de cada vez
            self._worker = threading.Thread(target=self._work, daemon=True)
            self._worker.start()

    def _work(self) -> None:
        while True:
            job = self._pending.get()
            if job.status == "error":  # cancelado enquanto esperava
                continue
            try:
                self._execute(job)
            except Exception:  # um erro fora da pipeline não pode parar a fila inteira
                logger.exception("erro inesperado no job %s", job.id)
                job.status, job.message, job.finished = "error", "erro inesperado no servidor; veja a janela do iniciador", time.time()

    def _deliver(self, job: Job) -> None:
        try:
            self.on_ready(job)
        except Exception:  # a cópia para o Drive não pode derrubar um job que já está pronto no PC
            logger.exception("não consegui copiar o job %s para a pasta do Drive", job.id)
            warning = "aviso: não consegui copiar para a pasta do Drive; confira a sincronização no PC"
            job.message = "\n".join(filter(None, [job.message, warning]))  # soma a outros avisos do job

    def _execute(self, job: Job) -> None:
        job.status = "running"
        try:
            if job.source_video and not job.cancelled:
                prepare_background(job)
            code = run_pipeline(job)
            if job.kind == "letra":
                ready = code == 0 and job.transcript.exists()
            else:
                ready = code == 0 and all(path.exists() for path in job.videos)  # lê o song.json dos cortes
                if ready:
                    job.ready_videos = job.videos  # guarda a lista: depois o song.json pode não estar mais lá
        except Exception:  # a pipeline nem chegou a rodar, ou o song.json não está lá
            logger.exception("erro inesperado no job %s", job.id)  # o detalhe com caminhos fica no terminal
            code, ready, job.message = 1, False, "erro inesperado no servidor; veja a janela do iniciador"
        if ready:
            job.status, job.stage, job.message, job.progress = "done", "Concluído", job.warning, 1.0
            if self.on_ready:  # depois do status: um aviso da cópia para o Drive fica na mensagem do job pronto
                self._deliver(job)
        else:
            job.message = job.message or f"a pipeline terminou com código {code}"  # antes do status: o polling para em error
            job.status = "error"
        job.finished = time.time()
