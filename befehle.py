"""Jarvis - was er kann.

route() erkennt eindeutige Befehle ohne Sprachmodell, deshalb reagiert Jarvis darauf sofort.
Alles andere geht ans Modell, das dieselben Aktionen ueber [ACTION:NAME] ausloesen kann.
"""

import ast
import asyncio
import operator
import os
import random
import re
import time
from dataclasses import dataclass, field
from urllib.parse import quote

import dokumente
import folien
import gedaechtnis
import netz
import pc
import screen_capture
from gehirn import Claude
from gespraech import get_weather
from llm import LLMError


@dataclass
class Result:
    text: str = ""                              # wird gesprochen
    card: dict | None = None                    # wird angezeigt
    ask: str = ""                               # Material, aus dem das Modell die Antwort formuliert
    buttons: list = field(default_factory=list)  # (Beschriftung, Funktion)


# ---------- Befehle erkennen ----------
POLITE = re.compile(r"^(?:(?:hey|hallo|ok|okay|ja|so|und|also|jarvis|bitte|dann|jetzt)[\s,!.]+)+", re.I)
CAN_YOU = re.compile(r"^(?:kannst|könntest|würdest|magst) du\s+|^(?:ich (?:möchte|will|hätte gerne?),? (?:gerne )?dass du)\s+", re.I)
FILLER = re.compile(r"\b(?:bitte|mir|mal eben|mal kurz|(?<!\d )mal(?! \d)|für mich|doch|eben|gerade|schnell|einfach)\b\s*", re.I)
MAKE = r"\b(?:erstell\w*|mach\w*|bau\w*|schreib\w*|erzeug\w*|verfass\w*|formulier\w*|entwirf|entwerfen|generier\w*|brauche)\b"
PC = r"(?:pc|computer|rechner|laptop)"
FOLDERS = "|".join(sorted(pc.FOLDER_NAMES, key=len, reverse=True))
AI = r"(claude|cloud|klod|clode|klaud|chat ?gpt|gemini|perplexity)"
QUESTION = re.compile(r"^(?:wie|warum|wieso|was|wer|wann|weshalb|welche\w*|ob)\b", re.I)

RULES = [(name, re.compile(pattern, re.I)) for name, pattern in [
    ("STILL", r"^(?:stopp?|sei still|ruhe|halt|abbrechen|vergiss es|schon gut)$"),
    ("HILFE", r"^was kannst du(?: alles)?$|^hilfe$|welche (?:funktionen|befehle)|deine (?:fähigkeiten|funktionen)"),
    # Texte erstellen
    ("PRAESENTATION", rf"(?=.*{MAKE}).*(?:präsentation|powerpoint|power point|foliensatz|vortrag)"),
    ("MAIL", rf"(?=.*(?:{MAKE}|schick\w*|send\w*)).*\b(?:e-?mails?|mails?)\b"),
    ("DOKUMENT", rf"(?!.* (?:auf|zu)$)(?=.*{MAKE}).*\b(?:word|dokument|brief|aufsatz|bewerbung|referat|bericht|konzept|businessplan|handout|anschreiben|lebenslauf)\b"),
    ("KI", rf"^frage?n?\s+(?:doch\s+)?{AI}\b[\s,:]*(.*)|^(.+?) {AI} fragen$"),
    # Merken
    ("NOTIZEN", r"(?:lies|zeig\w*|was steht in|öffne) (?:meine|die) notiz\w*"),
    ("NOTIZ", r"^(?:notiere?|schreib(?:e)? (?:auf|dir auf)|(?:mach|erstelle?) (?:dir )?(?:eine )?notiz)[\s,:]+(?:dass )?(.+)"),
    ("MERKEN", r"^(?:merke?|behalte?)(?: dir)?[\s,:]+(?:dass )?(.+)"),
    ("WISSEN", r"was (?:weißt du|hast du dir) (?:alles )?(?:über mich|gemerkt)|an was erinnerst du dich"),
    ("VERGESSEN", r"^vergiss (.+)"),
    # Zeit
    ("TIMER_WEG", r"(?:timer|wecker|erinnerung\w*).*(?:lösch\w*|abbrech\w*|aus|stopp\w*|weg)|(?:lösch\w*|stopp\w*|brich).*(?:timer|wecker|erinnerung)"),
    ("TIMER", r"(?=.*(?:timer|wecker|weck\w*|erinner\w*|sag\w* bescheid)).*(?:\d|\b(?:eine[rmn]?|zwei|drei|vier|fünf|zehn|fünfzehn|zwanzig|dreißig|halbe\w*)\b).*"),
    ("UHR", r"wie ?viel uhr|wie spät"),
    ("DATUM", r"welche[rsn]? (?:tag|datum)|der wievielte"),
    # Internet
    ("SUCHE", r"^(?:such\w*|google?|googel|recherchier\w*|schau\w*|guck\w*|finde?\w*)\b(?=.*\b(?:internet|netz|web|online|google)\b)\s*(.+)"),
    ("NEWS", r"\b(?:nachrichten|news|schlagzeilen)\b|was (?:gibt es neues|ist los|passiert) in der welt|was gibt es neues$"),
    ("WETTER", r"\bwetter\b|regnet es|regnen\b|\b(?:regen)?schirm\b|wie (?:warm|kalt) (?:ist|wird)"),
    ("ROUTE", r"(?:route|navigier\w*|wegbeschreibung|weg).*? (?:nach|zu[mr]?) (.+)|^wie komme ich (?:nach|zu[mr]?) (.+)"),
    # PC
    ("BILDSCHIRM", r"(?:was|schau\w*|sieh\w*|lies|guck\w*|erklär\w*).*(?:bildschirm|screen|monitor)"),
    ("FOTO", r"screenshot|bildschirmfoto|bildschirmaufnahme"),
    ("ABLAGE", r"zwischenablage|was ich kopiert habe|kopierten? text"),
    ("LISTE", rf"was (?:ist|liegt|habe ich|steht|befindet sich).*\b({FOLDERS})\b|welche dateien.*\b({FOLDERS})\b"),
    ("DESKTOP", r"^(?:zeig\w*|geh\w*) (?:den|meinen|zum|auf den)? ?desktop|^(?:alles|alle fenster) (?:minimieren|weg)$|^minimiere? (?:alles|alle fenster)$"),
    ("AUFRAEUMEN", rf"\b(?:räum\w*|sortier\w*|ordne|aufräumen)\b.*?\b({FOLDERS})\b|\b({FOLDERS})\b.*(?:aufräumen|sortieren|ordnen)"),
    ("ZURUECK", r"rückgängig"),
    ("ORDNER", r"^(?:erstell\w*|mach\w*|leg\w*) (?:einen |nen )?(?:neuen )?ordner(?: an)?(?: (?:auf|im|in) (?:dem|meinem|den)? ?desktop)?(?: an)?(?: namens| mit dem namen| mit namen| für)? ?(.*)"),
    ("AUSSCHALTEN", rf"(?:fahr\w*|schalt\w*).*\b{PC}\b.*(?:runter|herunter|aus)|\b{PC}\b (?:herunterfahren|runterfahren|ausschalten)"),
    ("NEUSTART", rf"start\w* .*\b{PC}\b.*neu\b|\b{PC}\b neu ?starten"),
    ("SPERREN", rf"sperre?\b.*(?:{PC}|bildschirm)|(?:{PC}|bildschirm) sperren"),
    ("TEMPO", r"wie schnell bist du|warum bist du so langsam|geschwindigkeit(?:stest)?$"),
    ("ZUSTAND", rf"\bakku\b|(?:zustand|status|auslastung|wie geht es|speicher(?:platz)?|wie voll).*(?:{PC}|system|festplatte|laufwerk|speicher)|systemstatus|speicherplatz"),
    ("LAUTSTAERKE", r"lautstärke.*?(\d+)|(\d+) prozent (?:lautstärke|laut)"),
    ("LAUTER", r"^(?:\w+ ){0,4}lauter(?: \w+)?$"),
    ("LEISER", r"^(?:\w+ ){0,4}leiser(?: \w+)?$"),
    ("STUMM", r"^(?:stumm\w*|ton (?:aus|an|weg)|(?:mach|schalt\w*) (?:den )?(?:ton|sound) (?:aus|an|weg|stumm))$"),
    ("NAECHSTES", r"näch?ste[srn]? (?:lied|song|titel|video)|überspring\w*"),
    ("VORHERIGES", r"(?:vorherige|letzte|voriges?)[srn]? (?:lied|song|titel)"),
    ("PAUSE", r"(?:musik|lied|song|video|spotify).*(?:pause|pausier\w*|anhalten|stopp\w*|aus|weiter\w*|fortsetzen)|^(?:pause|pausiere?)\b|(?:pausier\w*|stoppe?|halte).*(?:musik|lied|song|video)"),
    ("SPIELEN", r"^spiele?n? (?!.*\bspiel\b)(.+?)(?: ab)?$|^(.+) abspielen$"),
    # Dateien
    ("LESEN", r"^(?:lies|fass\w*|erklär\w*) (?:die |das |den )?(?:datei|dokument|pdf|präsentation) (.+?)(?: vor| zusammen)?$"),
    ("DATEI", r"^(?:such\w*|finde?\w*|wo ist|wo liegt|wo habe ich)\b.*?\b(?:datei|dokument|pdf|foto|bild|ordner)(?: namens| mit dem namen| über| mit| zu)? (.+)"),
    ("SUCHE", r"^(?:such\w*|google?|googel|recherchier\w*)\b (?:nach )?(.+)"),
    # Zufall und Rechnen
    ("MUENZE", r"\bmünze\b.*|kopf oder zahl"),
    ("WUERFEL", r"^(?:würfel\w*|wirf (?:einen|den) würfel)"),
    ("RECHNEN", r"^(?:was (?:ist|sind|ergibt)|wie ?viel (?:ist|sind)|rechne|berechne)?\s*(-?[\d(][\d\s.,()+\-*/x:×÷^%]*(?:(?:mal|plus|minus|durch|geteilt durch|hoch|prozent von)[\d\s.,()+\-*/x:×÷^%]*)*)$"),
    # Ganz am Ende, weil "mach ... auf" sehr viel trifft
    ("SCHLIESSEN", r"^(?:schließe?|beende|schließ) (.+)|^mach (.+) zu$|^(.+) (?:schließen|beenden|zumachen)$"),
    ("OEFFNEN", r"^(?:öffne|starte?|geh (?:auf|zu)|gehe auf|ruf|zeig\w*(?= (?:den|meinen) ordner)) (.+?)(?: auf| an)?$|^mach (.+) auf$|^(.+) (?:öffnen|starten|aufmachen|aufrufen)$"),
]]


def normalize(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip().rstrip(".!?, ")
    text = POLITE.sub("", text)
    text = CAN_YOU.sub("", text)
    text = FILLER.sub("", text).strip()
    return re.sub(r",? jarvis$", "", text, flags=re.I).strip()


# Mit Claude als Gehirn bleiben nur diese Handgriffe fest verdrahtet, alles andere darf er selbst durchdenken.
INSTANT = {"STILL", "TIMER_WEG", "UHR", "DATUM", "LAUTSTAERKE", "LAUTER", "LEISER", "STUMM", "NAECHSTES", "VORHERIGES", "PAUSE",
           "FOTO", "DESKTOP", "SPERREN", "RECHNEN", "SCHLIESSEN", "OEFFNEN"}


def instant(text: str) -> tuple[str, str] | None:
    """Kurzer, eindeutiger Handgriff? Bei allem anderen soll Claude den ganzen Satz verstehen."""
    short = normalize(text)
    if len(short.split()) > 6 or re.search(r"\b(?:und|dann|danach|aber|wenn|sobald|nicht)\b|[?,]\s*\w", short, re.I):
        return None
    found = route(text)
    if found and found[0] == "TIMER_WEG" and not re.search(r"\balle\b", short, re.I):
        return None  # welche Erinnerung gemeint ist, soll Claude nachsehen
    return found if found and found[0] in INSTANT else None


def route(text: str) -> tuple[str, str] | None:
    """(Aktion, Angabe) oder None, wenn das Sprachmodell entscheiden soll."""
    short = normalize(text)
    if len(short) > 300:
        return None
    for name, pattern in RULES:
        match = pattern.search(short)
        if not match:
            continue
        argument = next((g for g in match.groups() if g), "").strip(" ,:")
        if name in ("OEFFNEN", "SCHLIESSEN") and (QUESTION.match(short) or len(argument.split()) > 6):
            return None  # "Wie kann ich ein Konto eroeffnen"
        if name in ("MAIL", "PRAESENTATION", "DOKUMENT") and QUESTION.match(short):
            return None
        if name in ("KI", "PRAESENTATION", "DOKUMENT", "MAIL", "TIMER", "WETTER", "ABLAGE"):
            argument = short
        if name == "TIMER_WEG":  # "loesch die Erinnerung an den Zahnarzt" meint nur diese eine
            one = re.search(r"\b(?:an|für) (?:den |die |das |meine[nr]? |mein )?(.+?)(?: (?:löschen|abbrechen|stoppen|weg|aus))?$", short, re.I)
            argument = one[1] if one else "alle" if re.search(r"\balle\b", short, re.I) else ""
        return name, argument
    return None


# ---------- kleine Helfer ----------
NUMBERS = {"eine": 1, "einer": 1, "einem": 1, "einen": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "zehn": 10,
           "fünfzehn": 15, "zwanzig": 20, "dreißig": 30}


def parse_time(text: str, now: float | None = None) -> tuple[float, str] | None:
    """Sekunden bis zum Alarm und wofuer er ist."""
    now = now or time.time()
    text = re.sub(r"\b(" + "|".join(NUMBERS) + r")\b(?= (?:sekunde|minute|stunde))", lambda m: str(NUMBERS[m[0].lower()]), text, flags=re.I)
    text = re.sub(r"\b(?:einer )?(?:halben?) stunde", "30 minuten", text, flags=re.I)
    text = re.sub(r"\b(?:einer )?viertelstunde", "15 minuten", text, flags=re.I)
    seconds = 0.0
    for value, unit in re.findall(r"(\d+(?:[.,]\d+)?)[ -]?(sekunde|minute|stunde)", text, re.I):
        seconds += float(value.replace(",", ".")) * {"s": 1, "m": 60, "h": 3600}[{"sekunde": "s", "minute": "m", "stunde": "h"}[unit.lower()]]
    if not seconds:
        clock = re.search(r"\bum (\d{1,2})(?:(?::| uhr )(\d{2}))?(?: uhr)?\b", text, re.I)
        if not clock or int(clock[1]) > 23 or int(clock[2] or 0) > 59:
            return None
        day = time.localtime(now)
        target = time.mktime((day.tm_year, day.tm_mon, day.tm_mday + (1 if re.search(r"\bmorgen\b", text, re.I) else 0),
                              int(clock[1]), int(clock[2] or 0), 0, 0, 0, -1))
        if target <= now:
            target += 86400
        seconds = target - now
    if not 0 < seconds <= 7 * 86400:
        return None
    what = re.search(r"\b(?:daran,? )?dass (.+)|\b(?:an|ans) (?:den |die |das |meine[nr]? |mein )?(?!\d)(.+)", text, re.I)
    reason = next((g for g in what.groups() if g), "") if what else ""
    return seconds, re.sub(r"\s*\b(?:in \d+.*|um \d.*)$", "", reason).strip()


OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow,
             ast.USub: operator.neg}


def calculate(text: str) -> str:
    """Rechnen ohne Sprachmodell: das verrechnet sich gern."""
    text = text.lower().replace("geteilt durch", "/").replace("durch", "/").replace("prozent von", "/100*").replace("mal", "*")
    text = text.replace("plus", "+").replace("minus", "-").replace("hoch", "**").replace("^", "**").replace("% von", "/100*")
    text = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", text)
    text = re.sub(r"[x×]", "*", text)
    text = re.sub(r"[:÷]", "/", text).replace(",", ".").replace(" ", "")

    def solve(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = solve(node.left), solve(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
                raise ValueError("zu gross")
            return OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return -solve(node.operand)
        raise ValueError("kein Rechenausdruck")
    number = round(solve(ast.parse(text, mode="eval").body), 4)
    return f"{number:,.4f}".rstrip("0").rstrip(".").replace(",", "#").replace(".", ",").replace("#", ".")


SITES = {"youtube": "youtube.com", "gmail": "mail.google.com", "google": "google.com", "netflix": "netflix.com", "amazon": "amazon.de",
         "instagram": "instagram.com", "tiktok": "tiktok.com", "whatsapp": "web.whatsapp.com", "whatsapp web": "web.whatsapp.com",
         "facebook": "facebook.com", "twitch": "twitch.tv", "github": "github.com", "wikipedia": "de.wikipedia.org", "ebay": "ebay.de",
         "kleinanzeigen": "kleinanzeigen.de", "gmx": "gmx.net", "web.de": "web.de", "canva": "canva.com", "chatgpt": "chatgpt.com",
         "claude": "claude.ai", "gemini": "gemini.google.com", "reddit": "reddit.com", "x": "x.com", "linkedin": "linkedin.com",
         "google maps": "maps.google.com", "google drive": "drive.google.com", "disney plus": "disneyplus.com", "spotify": "open.spotify.com"}


def listing_card(title: str, paths: list[str]) -> Result:
    result = Result(card={"title": title, "lines": [os.path.basename(p) for p in paths]})
    result.buttons = [(f"{os.path.basename(p)[:32]} öffnen", lambda p=p: pc.start(p)) for p in paths[:4]]
    return result


# ---------- Ausfuehren ----------
class Skills:
    """Fuehrt Aktionen aus. app liefert: ai, config, status(text), later(coroutine), announce(result)."""

    def __init__(self, app):
        self.app = app
        self.claude = Claude()
        self.moves: list = []
        self.timers: dict = {}
        self.pending = None  # wartet auf ein Ja
        self.important = False  # fragt auch, wenn der Nutzer Rueckfragen abgestellt hat

    def names(self) -> set[str]:
        return {n[3:].upper() for n in dir(self) if n.startswith("do_")}

    async def run(self, name: str, argument: str = "") -> Result:
        try:
            result = await getattr(self, f"do_{name.lower()}")(argument)
            mode = self.app.config.get("rueckfragen")
            if self.pending and (mode == "nie" or mode == "wichtig" and not self.important):
                action, self.pending = self.pending, None
                return await action()
            return result
        except LLMError:
            raise
        except Exception as e:
            print(f"  {name}: {type(e).__name__}: {e}", flush=True)
            return Result("Das hat leider nicht geklappt.", {"title": "Fehler", "lines": [f"{type(e).__name__}: {e}"[:300]]})

    def confirm(self, question: str, action, important: bool = False) -> Result:
        self.pending, self.important = action, important
        return Result(question)

    def brain_for(self, wish: str):
        """Mit "... mit Claude" schreibt Claude den Inhalt, sonst das eigene Modell."""
        wants = re.search(r"\b(?:mit|von|über) (?:claude|cloud|klod|klaud)\b", wish, re.I)
        return self.claude if wants and self.claude.program() else self.app.ai

    # ----- Kleinigkeiten
    async def do_still(self, _): return Result()

    async def do_hilfe(self, _):
        return Result("Am PC Programme und Dateien öffnen, Mails, Briefe und Präsentationen schreiben, im Netz suchen und mir Dinge merken. Mit Claude als Gehirn deutlich mehr.")

    async def do_uhr(self, _):
        return Result(time.strftime("Es ist %H:%M Uhr."))

    async def do_datum(self, _):
        days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
        months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        d = time.localtime()
        return Result(f"Heute ist {days[d.tm_wday]}, der {d.tm_mday}. {months[d.tm_mon - 1]} {d.tm_year}.")

    async def do_muenze(self, _): return Result(random.choice(["Kopf.", "Zahl."]))

    async def do_wuerfel(self, _): return Result(f"Eine {random.randint(1, 6)}.")

    async def do_rechnen(self, text):
        try:
            return Result(f"Das macht {calculate(text)}.")
        except ZeroDivisionError:
            return Result("Durch null teile nicht einmal ich.")
        except (ValueError, SyntaxError, OverflowError, TypeError):
            return Result(ask=f"Rechne aus und nenne nur das Ergebnis: {text}")

    async def do_wetter(self, text):
        city = re.search(r"\bin ([A-ZÄÖÜ][\w-]+(?: (?:am|an der|im) [A-ZÄÖÜ]\w+| [A-ZÄÖÜ]\w+)?)", text)
        name = city[1] if city else self.app.config.get("city") or "Berlin"
        w = await asyncio.to_thread(get_weather, name)
        if not w:
            return Result("Das Wetter ist gerade nicht erreichbar.")
        tomorrow = "morgen" in text.lower() and w.get("tomorrow")
        spoken = (f"Morgen in {name}: {w['tomorrow']}." if tomorrow else
                  f"In {name} sind es {w['temp']} Grad, gefühlt {w['feels_like']}, {w['description']}.")
        lines = [f"Jetzt: {w['temp']} °C, {w['description']}"] + [f"{k}: {w[v]}" for k, v in (("Heute", "today"), ("Morgen", "tomorrow")) if w.get(v)]
        return Result(spoken, {"title": f"Wetter in {name}", "lines": lines})

    # ----- Zeit
    async def do_timer(self, text):
        parsed = parse_time(text if re.search(r"[a-z]", text, re.I) else f"{text} minuten")
        if not parsed:
            return Result("Für wann genau? Sag zum Beispiel: Erinnere mich in zehn Minuten an die Pizza.")
        return self.set_timer(*parsed)

    def set_timer(self, seconds: float, reason: str) -> Result:
        due = time.time() + seconds
        number = max([*self.timers, *gedaechtnis.reminders()], default=0) + 1
        gedaechtnis.keep_reminder(number, due, reason)
        self._run_timer(number, due, reason)
        clock = self.when(due)
        return Result(f"Läuft. Ich melde mich {clock}.", {"title": reason or "Timer", "lines": [f"Fällig {clock}. Ist Jarvis dann zu, meldet er sich beim nächsten Start."]})

    @staticmethod
    def when(due: float) -> str:
        today = time.strftime("%d.%m.%Y", time.localtime(due)) == time.strftime("%d.%m.%Y")
        return time.strftime("um %H:%M Uhr" if today else "am %d.%m.%Y um %H:%M Uhr", time.localtime(due))

    def _run_timer(self, number: int, due: float, reason: str):
        async def ring():
            try:
                # In Etappen, damit es auch nach dem Ruhezustand des PCs stimmt
                while (left := due - time.time()) > 0:
                    await asyncio.sleep(min(left, 30))
                if not self.app.clients:
                    return  # niemand da: bleibt gespeichert und kommt beim naechsten Start
                gedaechtnis.drop_reminder(number)
                await self.app.announce(Result(f"Kleine Erinnerung: {reason}." if reason else "Die Zeit ist um.", {"title": reason or "Timer abgelaufen", "lines": [time.strftime("%H:%M Uhr")]}))
            finally:
                self.timers.pop(number, None)  # beim Beenden bleibt die Datei stehen, nur der Wecker endet
        self.timers[number] = self.app.later(ring())

    def restore_timers(self):
        """Nach dem Start: kuenftige Erinnerungen wieder scharf stellen."""
        for number, entry in gedaechtnis.reminders().items():
            if number not in self.timers and entry["zeit"] > time.time():
                self._run_timer(number, entry["zeit"], entry["woran"])

    def missed_timers(self) -> list[str]:
        """Was faellig wurde, waehrend Jarvis zu war. Wird genau einmal gemeldet."""
        missed = [(n, e) for n, e in gedaechtnis.reminders().items() if n not in self.timers and e["zeit"] <= time.time()]
        for number, _ in missed:
            gedaechtnis.drop_reminder(number)
        return [f"{e['woran'] or 'Timer'}, fällig {self.when(e['zeit'])}" for _, e in sorted(missed, key=lambda m: m[1]["zeit"])]

    def cancel_timers(self, which: str = "") -> list[str]:
        """Eine bestimmte Erinnerung absagen, nach Nummer oder Stichwort. Ohne Angabe alle."""
        words, gone = re.findall(r"\w+", which.lower()), []
        for number, entry in gedaechtnis.reminders().items():
            if not words or words == [str(number)] or all(w in entry["woran"].lower() for w in words):
                gedaechtnis.drop_reminder(number)
                if task := self.timers.get(number):
                    task.cancel()
                gone.append(entry["woran"] or "Timer")
        return gone

    async def do_timer_weg(self, which):
        items = sorted(gedaechtnis.reminders().values(), key=lambda e: e["zeit"])
        if not which and len(items) > 1:
            return Result("Welche davon? Sag zum Beispiel: Lösch die Erinnerung an den Zahnarzt. Oder: Lösch alle Timer.",
                          {"title": "Offene Erinnerungen", "lines": [f"{e['woran'] or 'Timer'}, {self.when(e['zeit'])}" for e in items[:12]]})
        which = "" if which == "alle" else which
        gone = self.cancel_timers(which)
        if which:
            return Result(f"Abgesagt: {', '.join(gone)}." if gone else f"Eine Erinnerung an {which} finde ich nicht.")
        return Result("Alle Timer sind aus." if gone else "Es läuft gerade kein Timer.")

    # ----- Merken
    async def do_merken(self, fact):
        gedaechtnis.remember(fact)
        self.app.refresh_memory()
        return Result("Gemerkt.", {"title": "Gedächtnis", "lines": [fact]})

    async def do_wissen(self, _):
        items = gedaechtnis.facts()
        return Result("Das hier habe ich mir gemerkt." if items else "Noch nichts. Sag einfach: Merk dir, dass.",
                      {"title": "Gedächtnis", "lines": items} if items else None)

    async def do_vergessen(self, what):
        if what.strip().lower() == "alles":
            async def go():
                self.app.forget("alles")
                self.app.refresh_memory()
                return Result("Alles vergessen. Wir fangen von vorne an.")
            return self.confirm("Soll ich wirklich alles vergessen, auch unsere Gespräche und deine Routinen?", go, True)
        found = gedaechtnis.talks_about(what)
        count = self.app.forget(what, len(found) <= 3)
        self.app.refresh_memory()
        if len(found) > 3:
            async def talks_too():
                self.app.forget(what)
                return Result("Auch die Gespräche sind gelöscht.")
            return self.confirm(f"{'Der Merksatz ist weg. ' if count else ''}Soll ich auch {len(found)} frühere Gespräche löschen, in denen {what} vorkommt?", talks_too, True)
        count += len(found)
        return Result("Schon vergessen." if count else "Dazu hatte ich mir nichts gemerkt.")

    def _notes(self): return os.path.join(pc.work_folder(), "Notizen.txt")

    async def do_notiz(self, text):
        with open(self._notes(), "a", encoding="utf-8") as f:
            f.write(time.strftime("%d.%m.%Y %H:%M  ") + text + "\n")
        return Result("Notiert.", {"title": "Notiz", "lines": [text]}, buttons=[("Notizen öffnen", lambda: pc.start(self._notes()))])

    async def do_notizen(self, _):
        try:
            with open(self._notes(), encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()][-8:]
        except OSError:
            lines = []
        if not lines:
            return Result("Es gibt noch keine Notizen.")
        return Result("Hier sind die letzten Notizen.", {"title": "Notizen", "lines": lines}, buttons=[("Notizen öffnen", lambda: pc.start(self._notes()))])

    # ----- Internet
    async def do_suche(self, query):
        query = re.sub(r"^(?:im (?:internet|netz|web)|online|bei google|auf google)\s*(?:nach\s*)?|\s*(?:im (?:internet|netz|web)|online|bei google)$", "", query, flags=re.I)
        query = re.sub(r"^nach\s+", "", query).strip()
        await self.app.status(f"Ich suche: {query}")
        text, hits = await netz.search(query)
        if not hits:
            return Result("Dazu finde ich gerade nichts.", buttons=[("Bei Google suchen", lambda: netz.open_url(f"https://www.google.com/search?q={quote(query)}"))],
                          card={"title": query, "lines": ["Keine Treffer. Vielleicht fehlt die Internetverbindung."]})
        result = Result(ask=f"Beantworte mit diesen Suchergebnissen: {query}\n\n{text}",
                        card={"title": f"Gefunden zu: {query}", "lines": [h["title"] for h in hits[:4]]})
        result.buttons = [(re.sub(r"^www\.", "", re.split(r"/+", h["url"])[1]), lambda u=h["url"]: netz.open_url(u)) for h in hits[:4]]
        return result

    async def do_news(self, _):
        items = await netz.news()
        if not items:
            return Result("Die Nachrichten sind gerade nicht erreichbar.")
        result = Result(ask="Fasse die Nachrichtenlage in hoechstens vier Saetzen zusammen:\n\n" + "\n".join(f"{n['title']}: {n['text']}" for n in items),
                        card={"title": "Tagesschau", "lines": [n["title"] for n in items]})
        result.buttons = [("tagesschau.de öffnen", lambda: netz.open_url("https://www.tagesschau.de"))]
        return result

    async def do_route(self, place):
        netz.open_url(f"https://www.google.com/maps/dir/?api=1&destination={quote(place)}")
        return Result(f"Die Route nach {place} ist offen.")

    async def do_spielen(self, text):
        match = re.match(r"(.+?) (?:auf|bei|in|über) (youtube|spotify)$", text, re.I)
        what, where = (match[1], match[2].lower()) if match else (text, "")
        what = re.sub(r"^(?:das lied|den song|das video|musik von|etwas von|was von)\s+", "", what, flags=re.I)
        if where != "youtube" and pc.WINDOWS and pc.find_app("Spotify", pc.load_apps()):
            pc.start(f"spotify:search:{quote(what)}")
            return Result(f"Spotify zeigt {what}.")
        netz.open_url(f"https://www.youtube.com/results?search_query={quote(what)}")
        return Result(f"YouTube zeigt {what}.")

    async def do_ki(self, text):
        match = re.search(AI, text, re.I)
        which = match[1].lower().replace(" ", "") if match else "claude"
        question = re.sub(rf"^frage?n?\s+(?:doch\s+)?{AI}\b[\s,:]*(?:mal\s+)?|\s*{AI} fragen$", "", text, flags=re.I).strip()
        if which not in ("chatgpt", "gemini", "perplexity"):
            which = "claude"
        if which == "claude" and question and self.claude.program():
            await self.app.status("Claude denkt nach")
            answer = await self.claude.ask(f"{question}\n\nAntworte auf Deutsch, ohne Markdown. Beginne mit einem Absatz aus hoechstens drei Saetzen, der fuer sich allein steht.")
            return Result(answer.split("\n\n")[0][:600], {"title": "Claude", "text": answer, "copy": answer})
        address = {"claude": "https://claude.ai/new?q=", "chatgpt": "https://chatgpt.com/?q=", "perplexity": "https://www.perplexity.ai/search?q="}.get(which)
        label = {"claude": "Claude", "chatgpt": "ChatGPT", "gemini": "Gemini", "perplexity": "Perplexity"}[which]
        netz.open_url(address + quote(question) if address and question else {"claude": "https://claude.ai", "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com/app", "perplexity": "https://www.perplexity.ai"}[which])
        card = {"title": label, "text": question, "copy": question} if question else None
        return Result(f"{label} ist offen" + (". Die Frage lässt sich hier kopieren." if question and not address else ", die Frage steht schon drin." if question else "."), card)

    # ----- Schreiben
    async def _create(self, wish, kind, ending, prompt, schema, write):
        brain = self.brain_for(wish)

        async def work():
            try:
                data = await brain.ask_json(prompt, schema)
                path = pc.new_path(str(data.get("titel") or kind), ending)
                await asyncio.to_thread(write, data, path)
            except Exception as e:
                print(f"  {kind}: {type(e).__name__}: {e}", flush=True)
                await self.app.announce(Result(str(e) if isinstance(e, LLMError) else f"{kind} hat nicht geklappt. Ein zweiter Versuch hilft oft."))
                return
            await self.app.announce(Result(f"Fertig: {kind} liegt bereit.", {"title": os.path.basename(path), "lines": [f"Gespeichert in {os.path.dirname(path)}"]},
                                           buttons=[("Öffnen", lambda: pc.start(path)), ("Ordner zeigen", lambda: pc.start(os.path.dirname(path)))]))
        self.app.later(work())
        helper = " Claude schreibt mit." if brain is self.claude else ""
        return Result(f"Ich setze mich daran und sage Bescheid.{helper}", {"title": f"{kind} entsteht", "lines": ["Das kann ein paar Minuten dauern."]})

    async def do_praesentation(self, wish):
        count = re.search(r"(\d+)\s*(?:folien|seiten|slides)", wish, re.I)
        slides = max(3, min(12, int(count[1]))) if count else 6
        return await self._create(wish, "Die Präsentation", ".pptx", dokumente.deck_prompt(wish, slides), dokumente.DECK, lambda data, path: folien.build(dokumente.simple_deck(data), path))

    async def do_dokument(self, wish):
        return await self._create(wish, "Das Dokument", ".docx", dokumente.document_prompt(wish), dokumente.DOCUMENT, dokumente.write_document)

    async def do_mail(self, wish):
        await self.app.status("Ich schreibe die E-Mail")
        name = self.app.config.get("user_name") or "mir"
        data = await self.brain_for(wish).ask_json(dokumente.mail_prompt(wish, name), dokumente.MAIL)
        subject, text, to = str(data.get("betreff", "")), str(data.get("text", "")), gedaechtnis.address_of(wish)
        program, gmail = dokumente.mail_links(to, subject, text)
        return Result("Der Entwurf steht. Lies ihn durch, abgeschickt wird er erst von dir.",
                      {"title": subject or "E-Mail", "lines": [f"An: {to or '(Adresse fehlt noch)'}"], "text": text, "copy": text},
                      buttons=[("Im Mailprogramm öffnen", lambda: pc.start(program)), ("In Gmail öffnen", lambda: netz.open_url(gmail))])

    # ----- PC
    async def open_known(self, name) -> Result | None:
        """Webadresse, Ordner, Programm oder bekannte Seite oeffnen. None, wenn nichts davon passt."""
        name = re.sub(r"^(?:den ordner|die datei|das programm|die app|die seite|die website|den|die|das|meinen?|meine)\s+", "", name, flags=re.I).strip()
        name = re.sub(r"\s+(?:programm|app|ordner)$", "", name, flags=re.I)
        key = name.lower()
        if re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:de|com|net|org|io|ai|tv|eu|at|ch|info|app|dev)(?:/\S*)?", key):
            return Result(f"{name} ist offen.") if netz.open_url(name) else Result("Das ist keine Webadresse.")
        if key in pc.FOLDER_NAMES:
            pc.start(pc.folder(pc.FOLDER_NAMES[key]))
            return Result(f"Der Ordner {pc.FOLDER_NAMES[key]} ist offen.")
        if found := await asyncio.to_thread(pc.open_app, name):
            return Result(f"{found} startet.")
        if key in SITES:
            netz.open_url(SITES[key])
            return Result(f"{name} ist im Browser offen.")
        return None

    async def do_oeffnen(self, name):
        if result := await self.open_known(name):
            return result
        name = re.sub(r"^(?:den ordner|die datei|den|die|das|meinen?|meine)\s+", "", name, flags=re.I).strip()
        hits = await asyncio.to_thread(pc.find_files, name)
        if hits:
            pc.start(hits[0])
            return Result(f"{os.path.splitext(os.path.basename(hits[0]))[0]} ist offen.", {"title": "Geöffnet", "lines": [hits[0]]})
        return Result(f"Ein Programm oder eine Datei namens {name} finde ich hier nicht.",
                      {"title": f"„{name}“ nicht gefunden", "lines": ["Weder unter den Programmen noch in deinen Ordnern."]},
                      buttons=[("Im Internet suchen", lambda: netz.open_url(f"https://www.google.com/search?q={quote(name)}"))])

    async def do_schliessen(self, name):
        name = re.sub(r"^(?:das programm|den|die|das)\s+", "", name, flags=re.I)
        return Result(f"{name} ist zu." if await asyncio.to_thread(pc.close_app, name) else f"Ein offenes Fenster von {name} sehe ich nicht.")

    async def do_datei(self, name):
        hits = await asyncio.to_thread(pc.find_files, name)
        if not hits:
            return Result(f"Zu {name} finde ich in deinen Ordnern nichts.")
        result = listing_card(f"Gefunden: {name}", hits)
        result.text = "Hier ist sie." if len(hits) == 1 else f"{len(hits)} Treffer."
        return result

    async def do_lesen(self, name):
        hits = [h for h in await asyncio.to_thread(pc.find_files, name) if h.lower().endswith(dokumente.READABLE)]
        text = await asyncio.to_thread(dokumente.read_file, hits[0]) if hits else ""
        if not text:
            return Result(f"Eine lesbare Datei zu {name} finde ich nicht.")
        result = listing_card("Gelesen", hits[:1])
        result.ask = f"Fasse diese Datei zusammen ({os.path.basename(hits[0])}):\n\n{text}"
        return result

    async def do_liste(self, name):
        place = pc.FOLDER_NAMES.get(name.lower(), "Desktop")
        folders, files = await asyncio.to_thread(pc.listing, place)
        total = len(folders) + len(files)
        if not total:
            return Result(f"{place}: komplett leer.")
        lines = [f"{f} (Ordner)" for f in folders] + files
        return Result(" und ".join(filter(None, [f"{len(files)} {'Datei' if len(files) == 1 else 'Dateien'}" if files else "", f"{len(folders)} Ordner" if folders else ""])) + ".", {"title": place, "lines": lines[:14] + ([f"und {total - 14} weitere"] if total > 14 else [])},
                      buttons=[("Ordner öffnen", lambda: pc.start(pc.folder(place)))])

    async def do_aufraeumen(self, name):
        place = pc.FOLDER_NAMES.get(name.lower(), "Desktop")

        async def go():
            self.moves = await asyncio.to_thread(pc.tidy, place)
            if not self.moves:
                return Result("Da gibt es nichts zu sortieren.")
            return Result(f"{len(self.moves)} Dateien einsortiert. Mit rückgängig kommt alles zurück.",
                          {"title": f"{place} aufgeräumt", "lines": ["Alles liegt jetzt im Ordner Sortiert, nach Art getrennt."]},
                          buttons=[("Ordner öffnen", lambda: pc.start(os.path.join(pc.folder(place), "Sortiert")))])
        return self.confirm(f"Ich verschiebe lose Dateien aus {place} in den Unterordner Sortiert. Gelöscht wird nichts. Einverstanden?", go)

    async def do_zurueck(self, _):
        count, self.moves = pc.undo(self.moves), []
        return Result(f"{count} Dateien liegen wieder am alten Platz." if count else "Es gibt nichts, was ich zurücknehmen könnte.")

    async def do_ordner(self, name):
        path = pc.new_path(name or "Neuer Ordner", "", pc.folder("Desktop"))
        os.makedirs(path)
        return Result(f"Der Ordner {os.path.basename(path)} liegt auf dem Desktop.", buttons=[("Öffnen", lambda: pc.start(path))], card={"title": os.path.basename(path), "lines": [path]})

    async def do_bildschirm(self, wish):
        await self.app.status("Ich sehe mir den Bildschirm an")
        return Result(await screen_capture.describe_screen(self.app.ai))

    async def do_foto(self, _):
        path = await asyncio.to_thread(pc.screenshot)
        return Result("Bildschirmfoto gespeichert.", {"title": os.path.basename(path), "lines": [os.path.dirname(path)]}, buttons=[("Öffnen", lambda: pc.start(path))])

    async def do_ablage(self, wish):
        text = (await asyncio.to_thread(pc.clipboard))[:6000]
        return Result(ask=f"{wish or 'Fasse zusammen'}. Das ist der Text aus der Zwischenablage:\n\n{text}") if text else Result("Die Zwischenablage enthält keinen Text.")

    async def do_desktop(self, _):
        pc.show_desktop()
        return Result("Bitte sehr.")

    async def do_lautstaerke(self, percent):
        percent = max(0, min(100, int(re.search(r"\d+", percent)[0])))
        await asyncio.to_thread(pc.volume, percent)
        return Result(f"{percent} Prozent.")

    async def _press(self, key, times=1, text=""):
        await asyncio.to_thread(pc.press, pc.KEYS[key], times=times)
        return Result(text)

    async def do_lauter(self, _): return await self._press("lauter", 6, "Lauter.")
    async def do_leiser(self, _): return await self._press("leiser", 6, "Leiser.")
    async def do_stumm(self, _): return await self._press("stumm")
    async def do_pause(self, _): return await self._press("pause")
    async def do_naechstes(self, _): return await self._press("weiter")
    async def do_vorheriges(self, _): return await self._press("zurueck", 2)

    async def do_sperren(self, _):
        pc.lock()
        return Result("Gesperrt.")

    async def do_ausschalten(self, _): return self._power("aus", "Soll ich den PC wirklich herunterfahren?")
    async def do_neustart(self, _): return self._power("neustart", "Soll ich den PC wirklich neu starten?")

    def _power(self, kind, question):
        async def go():
            pc.power(kind)
            return Result("In zehn Sekunden ist es so weit.")
        return self.confirm(question, go)

    async def do_zustand(self, _):
        values = await asyncio.to_thread(pc.status)
        return Result(f"Prozessor bei {values['Prozessor']}, Speicher bei {values['Arbeitsspeicher'].split(' von')[0]}, {values['Festplatte'].split(' von')[0]}.".replace("%", "Prozent").replace("GB", "Gigabyte"),
                      {"title": "Zustand des PCs", "lines": [f"{k}: {v}" for k, v in values.items()]})

    async def do_tempo(self, _):
        ai = self.app.ai
        place, speed = await ai.where(), f"{ai.speed:.0f} Token pro Sekunde" if ai.speed else "noch nicht gemessen"
        return Result(f"Mein Modell rechnet {place}.", {"title": "Tempo", "lines": [f"Modell: {ai.models[0]}", f"Rechnet {place}", f"Letzte Antwort: {speed}", "Ab etwa 15 Token pro Sekunde klingt ein Gespräch flüssig."]})
