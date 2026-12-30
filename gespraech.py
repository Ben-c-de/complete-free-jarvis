"""Gemeinsam fuer PC und Raspberry Pi: Saetze trennen, Aktionen erkennen, Wetter."""

import asyncio
import json
import re
import urllib.parse
import urllib.request


def get_weather(city: str):
    """Aktuelles Wetter von wttr.in (kostenlos, ohne Schluessel)."""
    try:
        url = f"https://wttr.in/{urllib.parse.quote(city)}?format=j1&lang=de"
        req = urllib.request.Request(url, headers={"User-Agent": "curl"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            c = json.loads(resp.read())["current_condition"][0]
        return {
            "temp": c["temp_C"],
            "feels_like": c["FeelsLikeC"],
            "description": (c.get("lang_de") or c["weatherDesc"])[0]["value"],
        }
    except Exception as e:
        print(f"[jarvis] Wetter nicht verfuegbar: {e}", flush=True)
        return None


# Action parsing
ACTION_PATTERN = re.compile(r'\[ACTION:(\w+)\]\s*(.*?)$', re.DOTALL | re.MULTILINE)

def extract_action(text: str):
    match = ACTION_PATTERN.search(text)
    if match:
        clean = text[:match.start()].strip()
        return clean, {"type": match.group(1), "payload": match.group(2).strip()}
    return text, None


SENTENCE_END = re.compile(r'(?<=[a-zäöüß)“"][.!?…])\s+(?=[A-ZÄÖÜ„"\[])')


def split_sentences(buffer: str) -> tuple[list[str], str]:
    """Fertige Saetze abtrennen. Ab einer eckigen Klammer wird gewartet: dort beginnt evtl. eine Aktion."""
    head, bracket, tail = buffer.partition("[")
    parts = SENTENCE_END.split(head)
    ready, rest = [], ""
    for part in parts[:-1]:
        rest = f"{rest} {part}".strip()
        if len(rest) >= 20:  # sehr kurze Saetze zusammen mit dem naechsten sprechen
            ready.append(rest)
            rest = ""
    return ready, (f"{rest} " if rest else "") + parts[-1] + bracket + tail


async def think_and_speak(ai, speak, messages: list, system: str) -> tuple[str, str, dict | None]:
    """Antwort erzeugen und Satz fuer Satz an speak() geben, waehrend der Rest noch entsteht."""
    sentences: asyncio.Queue = asyncio.Queue()

    async def speaker():
        while (sentence := await sentences.get()) is not None:
            await speak(sentence)

    task = asyncio.create_task(speaker())
    reply = buffer = ""
    try:
        async for part in ai.stream(messages, system=system):
            reply += part
            buffer += part
            ready, buffer = split_sentences(buffer)
            for sentence in ready:
                sentences.put_nowait(sentence)
        rest, action = extract_action(buffer)
        sentences.put_nowait(rest)
        sentences.put_nowait(None)
        await task
    finally:
        task.cancel()
    spoken, _ = extract_action(reply)
    return reply.strip(), spoken.strip(), action
