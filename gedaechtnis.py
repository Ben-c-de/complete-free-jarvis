"""Jarvis - Gedaechtnis und Notizen. Alles bleibt auf diesem PC."""

import json
import os
import re

PATH = os.environ.get("JARVIS_MEMORY") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "gedaechtnis.json")
MAX_FACTS = 40


def facts() -> list[str]:
    try:
        with open(PATH, encoding="utf-8") as f:
            return [str(x) for x in json.load(f)]
    except (OSError, ValueError):
        return []


def _save(items: list[str]):
    with open(PATH + ".neu", "w", encoding="utf-8") as f:
        json.dump(items[-MAX_FACTS:], f, ensure_ascii=False, indent=2)
    os.replace(PATH + ".neu", PATH)


def remember(fact: str):
    _save([f for f in facts() if f.lower() != fact.lower()] + [fact])


def forget(what: str) -> int:
    """Eintraege loeschen, die alle genannten Woerter enthalten. "alles" leert das Gedaechtnis."""
    items = facts()
    words = re.findall(r"\w+", what.lower())
    keep = [] if words == ["alles"] else [f for f in items if not words or not all(w in f.lower() for w in words)]
    _save(keep)
    return len(items) - len(keep)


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
