"""
Jarvis - Stimme (kostenlos, ohne Schluessel).

edge    - natuerliche Microsoft-Stimme ueber das Internet (Paket edge-tts)
browser - Windows-/Chrome-Stimme, wird direkt im Browser erzeugt

Liefert diese Datei keinen Ton (b""), spricht automatisch der Browser.
"""

import asyncio
import re

import edge_tts

try:
    # Virenscanner wie Norton pruefen verschluesselte Verbindungen mit einem eigenen Zertifikat. Windows kennt es,
    # edge-tts nicht. Geprueft wird weiterhin, nur zusaetzlich gegen die Zertifikate, denen das System vertraut.
    from edge_tts.network import SSL_CTX
    SSL_CTX.load_default_certs()
except (ImportError, OSError) as e:
    print(f"  Stimme: Zertifikate von Windows nicht geladen: {type(e).__name__}", flush=True)

# Die "Multilingual"-Stimmen sind die neuere Generation und klingen am natuerlichsten.
VOICES = {
    "de-DE-FlorianMultilingualNeural": "Florian, natürlich",
    "de-DE-SeraphinaMultilingualNeural": "Seraphina, natürlich",
    "de-DE-ConradNeural": "Conrad, tief und förmlich",
    "de-DE-KillianNeural": "Killian, sachlich",
    "de-DE-KatjaNeural": "Katja, klar",
    "browser": "Windows-Stimme",
}
DEFAULT_VOICE = "de-DE-FlorianMultilingualNeural"


def clean_for_speech(text: str) -> str:
    """Markdown-Zeichen entfernen, die sonst mitgelesen wuerden."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"[*_`#]+", "", text).strip()


async def _edge(text: str, config: dict) -> bytes:
    speech = edge_tts.Communicate(
        text,
        config.get("tts_voice") or DEFAULT_VOICE,
        rate=config.get("tts_rate", "+0%"),
        pitch=config.get("tts_pitch", "+0Hz"),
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


def current_voice(config: dict) -> str:
    if config.get("tts_provider", "edge") != "edge":
        return "browser"
    return config.get("tts_voice") or DEFAULT_VOICE


def choose_voice(config: dict, voice: str) -> bool:
    if voice not in VOICES:
        return False
    config["tts_provider"] = "browser" if voice == "browser" else "edge"
    if voice != "browser":
        config["tts_voice"] = voice
    return True
