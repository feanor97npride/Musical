# Chamadas pagas: música no Sonauto (pelo fal) e imagens na OpenAI. Sem repetição automática, para não pagar duas vezes.
import base64
import os
import re

import httpx

from engine.songbook import Song

MUSIC_URL = "https://fal.run/sonauto/v2/text-to-music"
IMAGE_URL = "https://api.openai.com/v1/images/generations"
SIZES = {"16x9": "2048x1152", "9x16": "1152x2048"}
TIMEOUT = 600.0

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


def _key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"falta {name} no arquivo .env")
    return value


def _check(response: httpx.Response, service: str) -> None:
    if response.status_code >= 400:
        raise RuntimeError(f"{service} respondeu {response.status_code}: {response.text[:300]}")


def music_request(song: Song) -> dict:
    prompt = os.environ.get("MUSIC_STYLE", "").strip() or STYLE
    body = {"prompt": f"{prompt}. Theme: {song.theme or song.title}. {song.style}".strip(),
            "lyrics_prompt": song.lyrics_text(), "output_format": "mp3", "output_bit_rate": "192"}
    bpm = re.search(r"(\d{2,3})\s*bpm", song.style, re.I)
    if bpm:
        body["bpm"] = int(bpm[1])
    return body


def generate_music(song: Song) -> bytes:
    headers = {"Authorization": f"Key {_key('FAL_KEY')}"}
    with httpx.Client(timeout=TIMEOUT) as client:
        response = client.post(MUSIC_URL, json=music_request(song), headers=headers)
        _check(response, "Sonauto")
        audio = response.json()["audio"]
        url = (audio[0] if isinstance(audio, list) else audio)["url"]  # a doc do fal mostra os dois formatos
        download = client.get(url, follow_redirects=True)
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
    _check(response, "OpenAI")
    return base64.b64decode(response.json()["data"][0]["b64_json"])
