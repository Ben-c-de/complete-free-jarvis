"""Gemeinsam fuer PC und Raspberry Pi: Saetze trennen, Aktionen erkennen, Wetter."""

import asyncio
import json
import re
import urllib.parse
import urllib.request


SKY = {0: "klar", 1: "meist klar", 2: "leicht bewölkt", 3: "bedeckt", 45: "neblig", 48: "neblig mit Reif", 51: "leichter Nieselregen",
       53: "Nieselregen", 55: "starker Nieselregen", 56: "gefrierender Nieselregen", 57: "gefrierender Nieselregen", 61: "leichter Regen",
       63: "Regen", 65: "starker Regen", 66: "gefrierender Regen", 67: "gefrierender Regen", 71: "leichter Schneefall", 73: "Schneefall",
       75: "starker Schneefall", 77: "Schneegriesel", 80: "leichte Schauer", 81: "Schauer", 82: "heftige Schauer", 85: "Schneeschauer",
       86: "starke Schneeschauer", 95: "Gewitter", 96: "Gewitter mit Hagel", 99: "schweres Gewitter mit Hagel"}


def _load(url: str, **values) -> dict:
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(values)}", timeout=5) as resp:
        return json.loads(resp.read())


def get_weather(city: str):
    """Wetter von open-meteo.com (kostenlos fuer private Nutzung, ohne Schluessel)."""
    try:
        place = _load("https://geocoding-api.open-meteo.com/v1/search", name=city, count=1, language="de")["results"][0]
        data = _load("https://api.open-meteo.com/v1/forecast", latitude=place["latitude"], longitude=place["longitude"], timezone="auto",
                     current="temperature_2m,apparent_temperature,weather_code", forecast_days=2,
                     daily="weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max")
        now, days = data["current"], data["daily"]

        def day(i):
            return (f"{SKY.get(days['weather_code'][i], 'wechselhaft')}, {round(days['temperature_2m_min'][i])} bis "
                    f"{round(days['temperature_2m_max'][i])} Grad, Regen zu {days['precipitation_probability_max'][i] or 0} Prozent")
        return {"temp": round(now["temperature_2m"]), "feels_like": round(now["apparent_temperature"]),
                "description": SKY.get(now["weather_code"], "wechselhaft"), "today": day(0), "tomorrow": day(1)}
    except Exception as e:
        print(f"[jarvis] Wetter nicht verfuegbar: {type(e).__name__}: {e}", flush=True)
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
