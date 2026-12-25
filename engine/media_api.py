# Chamadas pagas: música no Treblo (antigo Sonauto) e imagens na OpenAI. Sem repetição automática, para não pagar duas vezes.
import base64
import os
import time
from pathlib import Path

import httpx

from engine.songbook import Song

MUSIC_URL = "https://api.treblo.com/v1/generations"
IMAGE_URL = "https://api.openai.com/v1/images/generations"
SIZES = {"16x9": "2048x1152", "9x16": "1152x2048"}
TIMEOUT = 600.0
POLLS, PAUSE = 30, 5  # até uns 15 minutos de espera por música

STYLE = "Brazilian gospel worship song sung in Brazilian Portuguese, congregational, emotional, clear lead vocal"

COVER_PROMPT = """Create a cinematic photorealistic image in {format} format. Light film grain, high contrast,
symmetrical composition.

Scene: a natural, biblically inspired landscape that expresses the theme of a gospel song titled "{title}"
(theme, in Portuguese: {theme}). Layered depth fading into atmospheric perspective, soft low mist.

Light: warm golden late-afternoon sun low on the right side (rule of thirds), starburst rays and long god rays,
a few golden elements drifting in the light. Sky gradient from deep navy blue (#0B1A33) at the top to warm
golden amber (#F2B552) at the horizon. Golden dust particles and warm bokeh. Blurred foliage vignette in the
bottom corners.

Top 35% of the frame: completely empty deep-blue sky, no objects, no leaves, no glow, reserved for a title.
Below that area: a small glowing golden treble clef intertwined with an infinity loop, centered, about 18% of
the image height, soft radiant glow.

Bottom third: a rustic aged wooden table, centered, seen from the front, holding exactly three symbolic objects
that represent the theme. A few golden coins and golden petals on the tabletop. Warm golden light from the
right rim-lighting the objects and wood grain. Keep the clef and all three objects fully inside the frame.

Mood: hope, worship, peace. Palette: navy blue and warm gold. No people, no faces.
No text, no letters, no logos, no watermark."""


# marcas de que a recusa é do conteúdo desta imagem, e não da conta ou da configuração
MODERATION = ("moderation_blocked", "content_policy_violation", "safety")


class SongRefused(RuntimeError):
    """O problema é desta música: as outras podem ser feitas."""


def _key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"falta {name} no arquivo .env")
    return value


def _check(response: httpx.Response, service: str) -> None:
    if response.status_code >= 400:
        raise RuntimeError(f"{service} respondeu {response.status_code}: {response.text[:300]}")


def _refused(response: httpx.Response, service: str) -> None:
    raise SongRefused(f"{service} recusou esta música ({response.status_code}): {response.text[:300]}")


def music_request(song: Song) -> dict:
    prompt = os.environ.get("MUSIC_STYLE", "").strip() or STYLE
    return {"prompt": f"{prompt}. Theme: {song.theme or song.title}. {song.style}".strip(),
            "lyrics": song.lyrics_text(), "output_format": "mp3", "output_bit_rate": 192}


def _start_song(client: httpx.Client, song: Song, task_file: Path) -> str:
    """Pede a música (é aqui que se paga) e anota o pedido, para uma nova tentativa não pagar de novo."""
    if task_file.exists():
        return task_file.read_text(encoding="utf-8").strip()
    response = client.post(f"{MUSIC_URL}/v3", json=music_request(song))
    if response.status_code in (400, 422):  # a letra ou o pedido; nada foi cobrado
        _refused(response, "Treblo")
    _check(response, "Treblo")
    task_id = response.json()["task_id"]
    task_file.write_text(task_id, encoding="utf-8")
    return task_id


def _wait_song(client: httpx.Client, task_id: str, task_file: Path, old: bool) -> str:
    """Espera a música ficar pronta e devolve o endereço do arquivo."""
    for _ in range(POLLS):
        response = client.get(f"{MUSIC_URL}/status/{task_id}", params={"wait": 30})
        if response.status_code == 404 and old:  # pedido antigo sumido; o arquivo fica, para não pagar sem saber
            raise SongRefused(f"o Treblo não reconhece mais o pedido guardado; para pagar outra vez, apague {task_file}")
        _check(response, "Treblo")
        status = response.json()
        if status in ("SUCCESS", "FAILURE"):
            break
        time.sleep(PAUSE)
    else:
        raise RuntimeError("a música ainda não ficou pronta; rode de novo depois (não paga outra vez)")
    result = client.get(f"{MUSIC_URL}/{task_id}")
    _check(result, "Treblo")
    if status == "FAILURE":
        task_file.unlink()  # música que falhou não é cobrada: a próxima tentativa pede outra
        raise SongRefused(f"o Treblo não gerou a música: {result.json().get('error_message')}")
    return result.json()["song_paths"][0]


def generate_music(song: Song, task_file: Path) -> bytes:
    headers = {"Authorization": f"Bearer {_key('TREBLO_API_KEY')}"}
    with httpx.Client(timeout=TIMEOUT, headers=headers) as client:
        old = task_file.exists()
        url = _wait_song(client, _start_song(client, song, task_file), task_file, old)
    download = httpx.get(url, timeout=TIMEOUT, follow_redirects=True)  # sem a chave: o arquivo é de outro endereço
    _check(download, "download da música")
    return download.content


def image_request(song: Song, ratio: str) -> dict:
    prompt = COVER_PROMPT.format(format="16:9 landscape" if ratio == "16x9" else "9:16 vertical",
                                 title=song.title, theme=song.theme or song.title)
    return {"model": os.environ.get("IMAGE_MODEL", "").strip() or "gpt-image-2.6-flare", "prompt": prompt,
            "size": SIZES[ratio], "quality": os.environ.get("IMAGE_QUALITY", "").strip() or "medium",
            "output_format": "jpeg", "n": 1}


def generate_image(song: Song, ratio: str) -> bytes:
    headers = {"Authorization": f"Bearer {_key('OPENAI_API_KEY')}"}
    response = httpx.post(IMAGE_URL, json=image_request(song, ratio), headers=headers, timeout=TIMEOUT)
    if response.status_code == 400 and any(mark in response.text for mark in MODERATION):
        _refused(response, "OpenAI")
    _check(response, "OpenAI")
    return base64.b64decode(response.json()["data"][0]["b64_json"])
