"""Voix off avec edge-tts (gratuit) + minutage de chaque mot pour les sous-titres."""
import asyncio
import json
from pathlib import Path

import edge_tts

# Voix grave, dramatique et rapide
VOICE = {"name": "fr-FR-RemyMultilingualNeural", "rate": "+12%", "pitch": "-6Hz"}


async def _synth(text: str, out: Path, voice: dict) -> list[dict]:
    com = edge_tts.Communicate(
        text, voice["name"], rate=voice["rate"], pitch=voice["pitch"], boundary="WordBoundary"
    )
    words = []
    with open(out, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "text": chunk["text"],
                    "start": chunk["offset"] / 1e7,
                    "end": (chunk["offset"] + chunk["duration"]) / 1e7,
                })
    return words


def synthesize(text: str, out: Path, voice: dict | None = None) -> list[dict]:
    """Écrit la voix en MP3 dans `out` et renvoie la liste des mots minutés."""
    words = asyncio.run(_synth(text, out, voice or VOICE))
    out.with_suffix(".words.json").write_text(json.dumps(words, ensure_ascii=False))
    return words
