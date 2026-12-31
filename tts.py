"""
Jarvis - Stimme (kostenlos, ohne Schluessel).

edge    - natuerliche Microsoft-Stimme ueber das Internet (Paket edge-tts)
browser - Windows-/Chrome-Stimme, wird direkt im Browser erzeugt

Liefert diese Datei keinen Ton (b""), spricht automatisch der Browser.
"""

import asyncio
import re
import time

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


_waiting: asyncio.Task | None = None  # vorab geoeffnete Verbindung fuer den naechsten Satz


async def _connect():
    import aiohttp
    from edge_tts import constants
    from edge_tts.communicate import SSL_CTX as context, connect_id
    from edge_tts.drm import DRM
    session = aiohttp.ClientSession(trust_env=True, timeout=aiohttp.ClientTimeout(total=None, sock_connect=5))
    try:
        socket = await session.ws_connect(f"{constants.WSS_URL}&ConnectionId={connect_id()}&Sec-MS-GEC={DRM.generate_sec_ms_gec()}"
                                          f"&Sec-MS-GEC-Version={constants.SEC_MS_GEC_VERSION}", compress=15, ssl=context,
                                          headers=DRM.headers_with_muid(constants.WSS_HEADERS))
    except BaseException:
        await session.close()
        raise
    return session, socket, time.time()


def prepare(config: dict):
    """Verbindung zur Stimme schon oeffnen, waehrend noch nachgedacht wird. Das spart etwa eine halbe Sekunde."""
    global _waiting
    if config.get("tts_provider", "edge") != "edge":
        return
    old, _waiting = _waiting, asyncio.create_task(_connect())
    _waiting.add_done_callback(lambda t: t.cancelled() or t.exception())  # Fehler sind egal, dann geht es den normalen Weg
    if old:
        old.add_done_callback(lambda t: t.cancelled() or t.exception() or asyncio.ensure_future(t.result()[0].close()))


async def _prepared(text: str, config: dict) -> bytes:
    """Ueber die vorbereitete Verbindung sprechen. b"", wenn das nicht geht."""
    global _waiting
    task, _waiting = _waiting, None
    if not task:
        return b""
    session = None
    try:
        from edge_tts.communicate import TTSConfig, connect_id, date_to_string, escape, mkssml, parse_binary_message, remove_incompatible_characters, ssml_headers_plus_data
        session, socket, since = await asyncio.wait_for(task, 3)
        if socket.closed or time.time() - since > 20:
            return b""
        voice = TTSConfig(config.get("tts_voice") or DEFAULT_VOICE, config.get("tts_rate", "+0%"), "+0%", config.get("tts_pitch", "+0Hz"), "SentenceBoundary")
        await socket.send_str(f"X-Timestamp:{date_to_string()}\r\nContent-Type:application/json; charset=utf-8\r\nPath:speech.config\r\n\r\n"
                              '{"context":{"synthesis":{"audio":{"metadataoptions":{"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"false"},'
                              '"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n')
        await socket.send_str(ssml_headers_plus_data(connect_id(), date_to_string(), mkssml(voice, escape(remove_incompatible_characters(text)).encode())))
        parts = []
        while True:
            message = await asyncio.wait_for(socket.receive(), 5)
            if isinstance(message.data, bytes):
                parts.append(parse_binary_message(message.data)[1])
            elif not isinstance(message.data, str):
                return b""  # Verbindung vorzeitig zu: lieber neu als halb
            elif "Path:turn.end" in message.data:
                return b"".join(parts)
    except Exception as e:
        print(f"  Stimme: ohne vorbereitete Verbindung ({type(e).__name__})", flush=True)
        return b""
    finally:
        if session:
            await session.close()


async def _edge(text: str, config: dict) -> bytes:
    if len(text) < 1000 and (audio := await _prepared(text, config)):
        return audio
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
