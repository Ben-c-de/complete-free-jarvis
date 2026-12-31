"""Jarvis - Gedaechtnis. Alles bleibt als Datei auf diesem PC.

  gedaechtnis.json   Merksaetze ueber den Nutzer, stehen in jedem Prompt
  verlauf.jsonl      fruehere Gespraeche, werden nur bei Bedarf durchsucht
  erinnerungen.json  gestellte Erinnerungen, ueberleben einen Neustart
  routinen.json      Ablaeufe, die der Nutzer Jarvis beigebracht hat
"""

import json
import os
import re
import time

PATH = os.environ.get("JARVIS_MEMORY") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "gedaechtnis.json")
MAX_FACTS = 200
MAX_TALKS = 3000      # so viele Wortwechsel bleiben im Verlauf
COMMON = set("aber alle auch auf aus bei bin bist damals dann das dass dein deine dem den der des die dir doch ein eine einem einen einer eines er es "
             "für gerade gesagt geredet gesprochen gestern haben hast hat hatte hatten ich ihr ist jarvis kann kannst mal man mein meine mich mir mit nach nicht noch "
             "oder schon sein sich sie sind über um und uns vom von vor war waren was weißt wenn wer wie wir wird wo worüber zu zum zur".split())


def _file(name: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(PATH)), name)


def _load(path: str, empty):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(empty)) else empty
    except (OSError, ValueError):
        return empty


def _store(path: str, data):
    with open(path + ".neu", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(path + ".neu", path)


# ---------- Merksaetze ----------
def facts() -> list[str]:
    return [str(x) for x in _load(PATH, [])]


def _save(items: list[str]):
    _store(PATH, items[-MAX_FACTS:])


def remember(fact: str):
    _save([f for f in facts() if f.lower() != fact.lower()] + [fact])


def talks_about(what: str) -> list[dict]:
    """Wortwechsel, die beim Vergessen mit geloescht wuerden."""
    words = re.findall(r"\w+", what.lower())
    return [t for t in talks() if words and mentions(f"{t['du']} {t['jarvis']}", words)]


def forget(what: str, with_talks: bool = True) -> int:
    """Merksaetze loeschen, die alle genannten Woerter enthalten, und auf Wunsch dieselben Stellen im Verlauf.
    "alles" leert Merksaetze, Verlauf und Routinen. Zurueck kommt die Zahl der Merksaetze."""
    items = facts()
    words = re.findall(r"\w+", what.lower())
    everything = words == ["alles"]
    keep = [] if everything else [f for f in items if not words or not all(w in f.lower() for w in words)]
    _save(keep)
    if everything:
        _write_talks([])
        _store(_file("routinen.json"), {})
    elif with_talks and (gone := talks_about(what)):
        _write_talks([t for t in talks() if t not in gone])
    return len(items) - len(keep)


def mentions(text: str, words: list[str]) -> bool:
    return set(words) <= set(re.findall(r"\w+", text.lower()))


# ---------- Verlauf ----------
def talks() -> list[dict]:
    found = []
    try:
        with open(_file("verlauf.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                    found.append({"zeit": float(entry["zeit"]), "du": str(entry["du"]), "jarvis": str(entry["jarvis"])})
                except (ValueError, KeyError, TypeError):
                    continue  # eine kaputte Zeile kostet nicht den ganzen Verlauf
    except OSError:
        pass
    return found


def _write_talks(items: list[dict]):
    path = _file("verlauf.jsonl")
    with open(path + ".neu", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in items)
    os.replace(path + ".neu", path)


def log(question: str, reply: str):
    with open(_file("verlauf.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"zeit": time.time(), "du": question[:2000], "jarvis": reply[:4000]}, ensure_ascii=False) + "\n")


def trim():
    """Beim Start: sehr alte Gespraeche fallen heraus."""
    items = talks()
    if len(items) > MAX_TALKS:
        _write_talks(items[-MAX_TALKS:])


def search(what: str = "", days: float = 0, limit: int = 8) -> list[dict]:
    """Passende fruehere Wortwechsel, die besten zuerst. Ohne Suchwoerter die neuesten."""
    items = [t for t in talks() if not days or t["zeit"] >= time.time() - days * 86400]
    # Nur der Wortanfang zaehlt, dann findet "Bewerbungen" auch "Bewerbung"
    words = {w[:max(4, len(w) - 3)] for w in re.findall(r"\w{2,}", what.lower()) if w not in COMMON}
    if not words:
        return items[-limit:][::-1]
    scored = [(sum(w in f"{t['du']} {t['jarvis']}".lower() for w in words), t["zeit"], t) for t in items]
    return [t for score, _, t in sorted(scored, key=lambda s: s[:2], reverse=True) if score][:limit]


# ---------- Erinnerungen ----------
def reminders() -> dict[int, dict]:
    found = {}
    for key, entry in _load(_file("erinnerungen.json"), {}).items():
        try:
            found[int(key)] = {"zeit": float(entry["zeit"]), "woran": str(entry["woran"])}
        except (ValueError, KeyError, TypeError):
            continue
    return found


def keep_reminder(number: int, due: float, reason: str):
    _store(_file("erinnerungen.json"), {**reminders(), number: {"zeit": due, "woran": reason}})


def drop_reminder(number: int):
    items = reminders()
    if items.pop(number, None):
        _store(_file("erinnerungen.json"), items)


# ---------- Routinen ----------
def routines() -> dict[str, str]:
    return {str(k): str(v) for k, v in _load(_file("routinen.json"), {}).items()}


def learn_routine(name: str, steps: str):
    _store(_file("routinen.json"), {**{k: v for k, v in routines().items() if k.lower() != name.lower()}, name: steps})


def drop_routine(name: str) -> bool:
    items = routines()
    keep = {k: v for k, v in items.items() if k.lower() != name.strip().lower()}
    if len(keep) < len(items):
        _store(_file("routinen.json"), keep)
    return len(keep) < len(items)


def address_of(text: str) -> str:
    """E-Mail-Adresse aus dem Auftrag oder aus dem Gedaechtnis, wenn dort Name und Adresse zusammenstehen."""
    mail = r"[\w.+-]+@[\w-]+\.[\w.-]*\w"
    if found := re.search(mail, text):
        return found[0]
    words = {w.lower() for w in re.findall(r"\w{3,}", text)} - {"mail", "schreib", "schreibe", "eine", "email", "dass", "ist", "von", "die"}
    for fact in reversed(facts()):
        address = re.search(mail, fact)
        if address and words & {w.lower() for w in re.findall(r"\w{3,}", fact.replace(address[0], ""))}:
            return address[0]
    return ""
