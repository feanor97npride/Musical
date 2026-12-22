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


def body(title: str, short: bool, number: int, lyrics: str, publish_at: str) -> dict:
    channel = os.environ.get("CHANNEL_NAME", "").strip() or "Laço de Luz Música"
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
    text = re.sub(r"[<>]", "", text + "\n\nMúsica e imagens criadas com inteligência artificial.")
    return {"snippet": {"title": heading, "description": text[:4900], "tags": [name, channel, *TAGS],
                        "categoryId": "10", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"},
            # privado com data marcada: fica público sozinho na hora, e dá para revisar antes no YouTube Studio
            "status": {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": True}}
