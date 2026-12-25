# Título, descrição e tags de cada vídeo enviado ao YouTube.
import os
import re

SHORT_TITLES = ("Ouça isto hoje: {title} 🙌", "{title}: um louvor para o seu coração 🙏",
                "Você precisa ouvir: {title} ✨", "{title} 🎶 Louvor gospel")
TAGS = ["louvor", "música gospel", "gospel", "música cristã", "louvor com letra", "adoração", "Jesus"]


def clean_lyrics(text: str) -> str:
    """Tira as marcações ([Verse]...) e as instruções entre parênteses em linha própria."""
    kept = [line.strip() for line in text.splitlines() if not re.fullmatch(r"\s*(\[.*\]|\(.*\))\s*", line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


MIX_TITLES = ("{n} Louvores para Renovar a sua Fé", "{n} Louvores para Acalmar o Coração",
              "{n} Louvores para Ouvir e Adorar", "{n} Louvores de Esperança")


def clock(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def channel_name() -> str:
    return os.environ.get("CHANNEL_NAME", "").strip() or "Laço de Luz Música"


def resource(heading: str, text: str, tags: list[str], publish_at: str) -> dict:
    text = re.sub(r"[<>]", "", text + "\n\nMúsica e imagens criadas com inteligência artificial.")
    return {"snippet": {"title": heading[:100], "description": text[:4900], "tags": tags,
                        "categoryId": "10", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"},
            # privado com data marcada: fica público sozinho na hora, e dá para revisar antes no YouTube Studio
            "status": {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": True}}


def mix_body(titles: list[str], starts: list[int], number: int, publish_at: str) -> dict:
    channel = channel_name()
    heading = MIX_TITLES[number % len(MIX_TITLES)].format(n=len(titles)) + f" | Louvor Gospel | {channel}"
    chapters = "\n".join(f"{clock(start)} {title}" for start, title in zip(starts, titles))
    text = (f"Uma seleção de louvores para ouvir do começo ao fim.\n\n{chapters}\n\n"
            f"Inscreva-se no {channel} para ouvir novos louvores.\n\n#louvor #musicagospel #Jesus")
    return resource(heading, text, ["louvores", channel, *TAGS], publish_at)


def body(title: str, short: bool, number: int, lyrics: str, publish_at: str) -> dict:
    channel = channel_name()
    name = re.sub(r"[<>]", "", title)
    if short:
        heading = SHORT_TITLES[number % len(SHORT_TITLES)].format(title=name)[:92] + " #Shorts"
        text = (f"Um trecho de \"{name}\". Ouça o louvor completo no canal {channel}.\n\n"
                "Envie para alguém que precisa de esperança.\n\n#louvor #musicagospel #Jesus")
    else:
        heading = f"{name} | Louvor Gospel | {channel}"[:100]
        text = (f"\"{name}\", um louvor para renovar a sua fé.\n\n"
                f"Inscreva-se no {channel} para ouvir novos louvores.\n\n"
                f"LETRA\n\n{clean_lyrics(lyrics)}\n\n#louvor #musicagospel #Jesus")
    return resource(heading, text, [name, channel, *TAGS], publish_at)


def body_for(item: dict, publish_at: str) -> dict:
    """Texto de um item da fila: mix ou vídeo de uma música."""
    if item.get("mix"):
        return mix_body(item["mix"]["titles"], item["mix"]["starts"], item["number"], publish_at)
    return body(item["song"], item["short"], item["number"], item["lyrics"], publish_at)
