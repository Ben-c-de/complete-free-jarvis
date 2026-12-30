"""
Jarvis - Stimme (kostenlos, ohne Schluessel).

edge    - natuerliche Microsoft-Stimme ueber das Internet (Paket edge-tts)
browser - Windows-/Chrome-Stimme, wird direkt im Browser erzeugt

Liefert diese Datei keinen Ton (b""), spricht automatisch der Browser.
"""

import asyncio
import re

import edge_tts

DEFAULT_VOICE = "de-DE-ConradNeural"


def clean_for_speech(text: str) -> str:
    """Markdown-Zeichen entfernen, die sonst mitgelesen wuerden."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"[*_`#]+", "", text).strip()


async def _edge(text: str, config: dict) -> bytes:
    speech = edge_tts.Communicate(
        text,
        config.get("tts_voice") or DEFAULT_VOICE,
        rate=config.get("tts_rate", "+5%"),
        pitch=config.get("tts_pitch", "-4Hz"),
    )
    parts = []
    async for chunk in speech.stream():
        if chunk["type"] == "audio":
            parts.append(chunk["data"])
    return b"".join(parts)


async def synthesize(text: str, config: dict) -> bytes:
    text = clean_for_speech(text)
    if not text or config.get("tts_provider", "edge") != "edge":
        return b""
    try:
        return await asyncio.wait_for(_edge(text, config), timeout=15)
    except Exception as e:
        print(f"  Stimme nicht erreichbar, Browser spricht: {type(e).__name__}: {e}", flush=True)
        return b""
