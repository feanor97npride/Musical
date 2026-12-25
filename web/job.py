# Um job da fila: opções, arquivos e o andamento lido da saída da pipeline.
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from engine.cuts import plan_cuts
from engine.names import variant_name
from engine.sync_check import PREFIX as SYNC_PREFIX
from engine.theme import FAILED_WARNING
from web.runner import hide_paths

STAGE_LINE = re.compile(r"^\[(\d+)/(\d+)\] (.+?)\.\.\.")
ERROR_LINE = re.compile(r"^erro: (.+)")
FRAME_LINE = re.compile(r"Rendered (\d+)/(\d+)")


@dataclass
class Job:
    id: str
    folder: Path
    audio: Path  # o nome do arquivo vira o nome da pasta de saída, por isso leva o nome da música
    style: str
    background: str
    clip: tuple[float, float] | None
    video: Path | None = None
    status: str = "queued"
    stage: str = "Na fila"
    message: str = ""
    cuts: int | None = None  # segundos por corte; None = um vídeo só
    ready_videos: list[Path] = field(default_factory=list)  # guardados quando o job termina
    step: int = 0  # etapa atual e total, lidos de "[3/7] ..." na saída da pipeline
    total: int = 0
    progress: float = 0.0  # de 0 a 1; nunca diminui (os cortes renderizam um depois do outro)
    background_image: Path | None = None  # imagem enviada pelo usuário; só vale com fundo "image"
    background_image_tiktok: Path | None = None  # imagem 9:16 do Full (duas imagens)
    source_video: Path | None = None  # MP4 original, quando ele é o fundo; a fila corta no formato do job
    format: str = "vertical"  # "horizontal" = 16:9 para o YouTube
    draft: dict | None = None  # textos para postar da letra (título, legenda, hashtags...); None = sem eles
    library_name: str | None = None  # pasta da música no Drive; None = envio pelo formulário (não vai para o Drive)
    kind: str = "video"  # "letra" = só transcreve a letra pelo áudio, sem vídeo
    warning: str = ""  # avisos da pipeline (sincronia, tema): continuam na mensagem do job pronto
    finished: float = 0.0  # quando terminou (time.time); a limpeza apaga jobs antigos
    process: object | None = None  # subprocess em andamento: o cancelamento mata este processo
    cancelled: bool = False  # pedido de cancelamento: a pipeline não começa, ou é morta

    @property
    def lyrics(self) -> Path:
        return self.folder / "lyrics.txt"

    @property
    def transcript(self) -> Path:
        return self.folder / "letra.txt"  # letra gerada pelo áudio (job kind "letra")

    @property
    def videos(self) -> list[Path]:
        """Arquivos prontos do job: um por corte, ou o vídeo único."""
        if not self.cuts:
            return [self.video]
        song = json.loads((self.video.parent / "song.json").read_text(encoding="utf-8"))
        return [self.video.parent / f"video-{variant_name(self.style, self.background, clip, self.format)}.mp4"
                for clip in plan_cuts(song, self.cuts)]

    def add_warning(self, text: str) -> None:
        """Aviso de um job pronto (a página e o Telegram mostram); soma aos que já existem."""
        self.message = f"{self.message}\n{text}" if self.message else text

    def read_line(self, line: str) -> None:
        stage = STAGE_LINE.match(line)
        if stage:
            self.step, self.total, self.stage, self.message = int(stage.group(1)), int(stage.group(2)), stage.group(3), ""
            self._advance(self.step - 1)
        if line.startswith(SYNC_PREFIX) or line == FAILED_WARNING:
            self.warning = f"{self.warning}\n{line}" if self.warning else line
        error = ERROR_LINE.match(line)
        if error:
            self.message = hide_paths(error.group(1))
        frame = FRAME_LINE.search(line)
        if frame:
            self.message = f"quadro {frame.group(1)} de {frame.group(2)}"
            if int(frame.group(2)):
                self._advance(self.step - 1 + int(frame.group(1)) / int(frame.group(2)))

    def _advance(self, steps_done: float) -> None:
        if self.total:
            self.progress = max(self.progress, min(steps_done / self.total, 1.0))

    def to_dict(self) -> dict:
        data = {"status": self.status, "stage": self.stage, "message": self.message, "kind": self.kind,
                "step": self.step, "total": self.total, "progress": round(self.progress, 3)}
        if self.status == "done":
            data["videos"] = [path.name for path in self.ready_videos]
        return data
