"""Jarvis - gestaltete PowerPoint-Praesentationen.

Das Sprachmodell liefert Inhalt, Farben, Schriften und fuer jede Folie die passende Art.
Hier werden daraus Folien gebaut: Texte werden so gross wie moeglich gesetzt, ohne ueberzulaufen.
"""

import io
import re

import httpx
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

import netz

# Gehoeren zu Windows, sehen also ueberall gleich aus. Zahl: mittlere Zeichenbreite im Verhaeltnis zur Schriftgroesse.
FONTS = {"Georgia": .53, "Segoe UI": .54, "Segoe UI Semibold": .56, "Bahnschrift": .53, "Constantia": .52, "Corbel": .50, "Candara": .50,
         "Cambria": .51, "Trebuchet MS": .53, "Palatino Linotype": .53, "Franklin Gothic Medium": .51, "Calibri": .50}
KINDS = ["titel", "aussage", "punkte", "vergleich", "ablauf", "zahl", "diagramm", "tabelle", "bild", "zitat", "schluss"]

TEXT = {"type": "string"}
NUMBER = {"type": "number"}


def many(item):
    return {"type": "array", "items": item}


def form(required=(), **fields):
    return {"type": "object", "properties": fields, "required": list(required)}


SCHEMA = form(
    ["titel", "design", "folien"],
    titel=TEXT,
    design=form(["dunkel", "hell", "akzent", "schrift_titel", "schrift_text", "stimmung", "motiv"], dunkel=TEXT, hell=TEXT, akzent=TEXT,
                schrift_titel={"enum": list(FONTS)}, schrift_text={"enum": list(FONTS)},
                stimmung={"enum": ["hell", "dunkel"]}, motiv={"enum": ["kante", "kreis", "ohne"]}),
    folien=many(form(["art", "titel", "notiz"], art={"enum": KINDS}, titel=TEXT, text=TEXT, notiz=TEXT, quelle=TEXT, bildsuche=TEXT,
                     punkte=many(form(["kurz"], kurz=TEXT, text=TEXT)),
                     links=form(["titel", "punkte"], titel=TEXT, punkte=many(TEXT)), rechts=form(["titel", "punkte"], titel=TEXT, punkte=many(TEXT)),
                     zahl=TEXT, person=TEXT, spalten=many(TEXT), zeilen=many(many(TEXT)),
                     diagramm=form(["form", "kategorien", "werte"], form={"enum": ["saeulen", "balken", "linie", "ring"]}, kategorien=many(TEXT), werte=many(NUMBER), einheit=TEXT))))

GUIDE = """Du bist ein sehr guter Praesentationsgestalter. Du lieferst Inhalt und Gestaltung einer deutschen PowerPoint-Praesentation als Daten.

INHALT
- Triff genau den Auftrag: Thema, Zweck, Publikum, Ton, Umfang, Wuensche. Nichts Allgemeines, das zu jedem Thema passen wuerde.
- Baue einen roten Faden: Jeder Folientitel ist eine Aussage (hoechstens 9 Woerter), und die Titel allein erzaehlen die ganze Geschichte.
- Sei konkret: Beispiele, Namen, Zahlen. Recherchiere Fakten mit der Websuche, wenn das Thema echte Zahlen oder Aktuelles braucht, und nenne sie in "quelle" (Herausgeber und Jahr). Erfinde nie Zahlen, Zitate oder Quellen.
- Wenig Text auf der Folie, das Ausfuehrliche kommt in "notiz": 3 bis 5 Saetze, die man genau so frei sprechen kann.
- Keine Gliederungsfolie, keine Floskeln, keine Emojis, keine Sternchen.

FOLIENARTEN (abwechseln, die Art muss zum Inhalt passen, nie dreimal dieselbe hintereinander)
- titel: erste Folie. titel, text (Untertitel), gern bildsuche
- aussage: ein starker Satz in "titel", ein Satz in "text"
- punkte: 2 bis 5 punkte mit kurz (hoechstens 5 Woerter) und text (hoechstens 18 Woerter)
- vergleich: links und rechts mit titel und 2 bis 4 kurzen punkten
- ablauf: 3 bis 5 punkte als echte Reihenfolge, kurz und text
- zahl: eine beeindruckende belegte Zahl in "zahl" (kurz, z. B. "62 %"), "text" erklaert sie in einem ganzen Satz, quelle
- diagramm: nur mit belegten Werten. diagramm mit form, kategorien, werte, einheit; "text" sagt, was man daran sieht; quelle
- tabelle: spalten (2 bis 5) und hoechstens 6 zeilen
- bild: grosses Foto, "text" mit hoechstens 45 Woertern, bildsuche
- zitat: echtes, belegtes Zitat in "text", person
- schluss: letzte Folie. titel als Fazit oder Aufforderung, bis zu 3 punkte
bildsuche: 1 bis 3 englische Woerter fuer eine Fotosuche, ein konkretes sichtbares Motiv. Hoechstens 4 Folien mit Bild.

DESIGN
- Farben als Hex ohne Raute, aus der Welt des Themas abgeleitet. "dunkel" ist sehr dunkel und farbig (nicht reines Schwarz), "hell" ist fast weiss, "akzent" kraeftig und deutlich anders als beide.
- Nennt der Auftrag Farben, Marke oder Stil, haben die Vorrang.
- Zwei Schriften, die zum Thema passen. Nicht immer dieselbe Kombination."""


def prompt(wish: str, about: str = "", slides: int | None = None) -> str:
    return (f"{GUIDE}\n\nAUFTRAG\n{wish}\n" + (f"Umfang: genau {slides} Folien, Titel- und Schlussfolie eingeschlossen.\n" if slides else "Umfang: so viele Folien, wie der Auftrag braucht, meist 7 bis 10.\n")
            + (f"\nDas ist ueber die Person bekannt, fuer die du arbeitest (nur benutzen, wo es passt):\n{about}\n" if about else ""))


def change_prompt(old: str, change: str) -> str:
    return (f"{GUIDE}\n\nDiese Praesentation gibt es schon:\n{old}\n\nAENDERUNGSWUNSCH\n{change}\n\n"
            "Gib die vollstaendige Praesentation zurueck. Aendere, was gewuenscht ist und was dadurch noetig wird, alles andere bleibt Wort fuer Wort gleich.")


# ---------- Farben ----------
def rgb(value, default: str) -> str:
    clean = str(value or "").strip().lstrip("#").upper()
    return clean if re.fullmatch(r"[0-9A-F]{6}", clean) else default


def light(color: str) -> float:
    parts = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (p / 12.92 if p <= .03928 else ((p + .055) / 1.055) ** 2.4 for p in parts)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + .05) / (y + .05)


def mix(a: str, b: str, share: float) -> str:
    return "".join(f"{round(int(a[i:i + 2], 16) * (1 - share) + int(b[i:i + 2], 16) * share):02X}" for i in (0, 2, 4))


def readable(color: str, ground: str, least: float) -> str:
    """Farbe so weit aufhellen oder abdunkeln, bis sie auf dem Grund gut lesbar ist."""
    target = "FFFFFF" if light(ground) < .2 else "000000"
    for step in range(11):
        mixed = mix(color, target, step / 10)
        if contrast(mixed, ground) >= least:
            return mixed
    return target


# ---------- Textgroesse ----------
def lines_needed(text: str, size: float, width: float, font: str) -> int:
    room = max(1.0, width * 72 / (size * FONTS.get(font, .54)))  # Zeichen pro Zeile
    total = 0
    for paragraph in str(text).split("\n"):
        used, rows = 0.0, 1
        for word in paragraph.split():
            if len(word) > room:
                return 999  # Wort wuerde mittendrin umbrechen: kleiner setzen
            if used and used + 1 + len(word) > room:
                used, rows = 0, rows + 1
            used += len(word) + (1 if used else 0)
        total += rows
    return total


def fit(texts, width: float, height: float, font: str, largest: int, smallest: int = 12, spacing: float = 1.2, gap: float = 0) -> int:
    """Groesste Schrift, mit der alle Absaetze in den Kasten passen."""
    texts = [texts] if isinstance(texts, str) else list(texts)
    for size in range(largest, smallest - 1, -1):
        if sum(lines_needed(t, size, width, font) for t in texts) * size * spacing / 72 + gap * (len(texts) - 1) <= height:
            return size
    return smallest


# ---------- Bilder ----------
AGENT = {"User-Agent": "JarvisAssistent/1.0 (private Nutzung)"}


def _smaller(url: str, width) -> str:
    """Wikimedia lehnt grosse Originale ab (Fehler 429) und bittet um Vorschaubilder in festen Breiten: https://w.wiki/GHai"""
    match = re.fullmatch(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w/\w\w/([^/?]+\.(?:jpe?g|png)))", url, re.I)
    size = next((s for s in (1920, 1280, 960) if s < (width or 0)), None)
    return f"{match[1]}/thumb/{match[2]}/{size}px-{match[3]}" if match and size else url


def _openverse(http, query: str) -> list[dict]:
    found = http.get("https://api.openverse.org/v1/images/", params={"q": query, "license": "cc0,pdm,by,by-sa", "size": "large", "aspect_ratio": "wide", "page_size": 8})
    found.raise_for_status()
    return [{"url": _smaller(r["url"], r.get("width")), "credit": f"{r.get('title') or 'Foto'}, {r.get('creator') or 'unbekannt'}, {str(r.get('license', '')).upper()} {r.get('license_version') or ''}".strip()}
            for r in found.json().get("results", []) if not r.get("mature")]


def _commons(http, query: str) -> list[dict]:
    found = http.get("https://commons.wikimedia.org/w/api.php", params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 10, "gsrsearch": f"{query} filetype:bitmap filew:>1200",
        "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 1920})
    found.raise_for_status()
    hits = []
    for page in sorted((found.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        name = lambda key: re.sub(r"<[^>]+>|\s+", " ", (meta.get(key) or {}).get("value", "")).strip()
        if info.get("thumburl") and info.get("width", 0) > info.get("height", 1) and name("LicenseShortName"):
            hits.append({"url": info["thumburl"], "credit": f"{re.sub(r'^File:|[.][a-zA-Z]+$', '', page['title'])[:60]}, {name('Artist')[:50] or 'unbekannt'}, {name('LicenseShortName')}, Wikimedia Commons"})
    return hits


def find_photo(query: str) -> tuple[bytes, str] | None:
    """Freies Foto suchen, das man mit Namensnennung benutzen darf."""
    from PIL import Image
    with httpx.Client(verify=netz.TRUST, timeout=12, follow_redirects=True, headers=AGENT) as http:
        for source in (_openverse, _commons):
            try:
                hits = source(http, query)
            except (httpx.HTTPError, ValueError, KeyError) as e:
                print(f"  Bildsuche: {type(e).__name__}", flush=True)
                continue
            for hit in hits[:4]:
                try:
                    resp = http.get(hit["url"])
                    if resp.status_code == 429:  # zu viele Anfragen: nicht weiter draengeln
                        print("  Bildsuche: Die Fotoquelle bittet um eine Pause.", flush=True)
                        break
                    if resp.status_code != 200 or len(resp.content) > 25_000_000:
                        continue
                    picture = Image.open(io.BytesIO(resp.content)).convert("RGB")
                    if picture.width < 800:
                        continue
                    picture.thumbnail((2000, 2000))
                    out = io.BytesIO()
                    picture.save(out, "JPEG", quality=85)
                    return out.getvalue(), hit["credit"]
                except (httpx.HTTPError, OSError, ValueError):
                    continue
    return None


# ---------- Folien bauen ----------
W, H, EDGE = 13.333, 7.5, .85


class Deck:
    def __init__(self, data: dict, photos: dict):
        design = data.get("design") or {}
        self.data, self.photos, self.credits, self.sources = data, photos, [], []
        self.dark, self.pale = rgb(design.get("dunkel"), "14213D"), rgb(design.get("hell"), "F7F8FA")
        if contrast(self.dark, self.pale) < 9:
            self.dark, self.pale = mix(self.dark, "000000", .55), mix(self.pale, "FFFFFF", .7)
        self.accent = rgb(design.get("akzent"), "F2A541")
        self.head = design.get("schrift_titel") if design.get("schrift_titel") in FONTS else "Georgia"
        self.body = design.get("schrift_text") if design.get("schrift_text") in FONTS else "Segoe UI"
        self.night, self.motif = design.get("stimmung") == "dunkel", design.get("motiv")
        self.file = Presentation()
        self.file.slide_width, self.file.slide_height = Inches(W), Inches(H)
        self._theme()

    def _theme(self):
        """Farben und Schriften auch ins Design der Datei schreiben: dann passen spaetere eigene Aenderungen dazu."""
        for rel in self.file.slide_masters[0].part.rels.values():
            if rel.reltype.endswith("/theme"):
                xml = rel.target_part.blob.decode("utf-8")
                for tag, font in (("majorFont", self.head), ("minorFont", self.body)):
                    xml = re.sub(rf'(<a:{tag}>\s*<a:latin typeface=")[^"]*', lambda m, f=font: m[1] + f, xml)
                for tag, color in (("dk2", self.dark), ("lt2", self.pale), ("accent1", self.accent)):
                    xml = re.sub(rf"<a:{tag}>.*?</a:{tag}>", f'<a:{tag}><a:srgbClr val="{color}"/></a:{tag}>', xml, flags=re.S)
                rel.target_part._blob = xml.encode("utf-8")

    # ----- Bausteine
    def new(self, ground: str, item: dict):
        self.slide = self.file.slides.add_slide(self.file.slide_layouts[5])
        self.slide.background.fill.solid()
        self.slide.background.fill.fore_color.rgb = RGBColor.from_string(ground)
        self.ground, self.corner_free = ground, True
        self.ink = self.pale if light(ground) < .3 else self.dark
        self.soft = readable(mix(self.ink, ground, .3), ground, 4.8)
        self.pop = readable(self.accent, ground, 3.2)
        self.panel = mix(ground, self.ink, .07)
        self.slide.notes_slide.notes_text_frame.text = str(item.get("notiz") or "")

    def shape(self, kind, x, y, w, h, color):
        shape = self.slide.shapes.add_shape(kind, *(Inches(v) for v in (x, y, w, h)))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color)
        shape.line.fill.background()
        if (style := shape._element.find(qn("p:style"))) is not None:
            shape._element.remove(style)  # sonst zeichnet PowerPoint Schatten
        return shape

    def box(self, x, y, w, h, color):
        return self.shape(MSO_SHAPE.RECTANGLE, x, y, w, h, color)

    def write(self, texts, x, y, w, h, size, color, font=None, bold=False, anchor="top", align="left", gap=0, spacing=1.05, shape=None):
        if shape is None:
            shape = self.slide.shapes.add_textbox(0, 0, 1, 1)
        shape.left, shape.top, shape.width, shape.height = (Inches(v) for v in (x, y, w, h))
        frame = shape.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[anchor]
        for i, text in enumerate([texts] if isinstance(texts, str) else texts):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align]
            p.line_spacing, p.space_before, p.space_after = spacing, Pt(0), Pt(gap)
            run = p.add_run()
            run.text = str(text)
            run.font.size, run.font.bold, run.font.name, run.font.color.rgb = Pt(size), bold, font or self.body, RGBColor.from_string(color)
        return shape

    def title(self, text, x=EDGE, y=.7, w=W - 2 * EDGE, h=1.25, largest=36, anchor="top", color=None):
        size = fit(text, w * .92, h, self.head, largest, 18, 1.12)  # fett laeuft breiter
        self.write(text, x, y, w, h, size, color or self.ink, self.head, "Semibold" not in self.head, anchor, spacing=.98, shape=self.slide.shapes.title)

    def photo(self, item, x, y, w, h) -> bool:
        """Foto randlos einsetzen, passend zugeschnitten."""
        found = self.photos.get(item.get("bildsuche"))
        if not found:
            return False
        picture = self.slide.shapes.add_picture(io.BytesIO(found[0]), Inches(x), Inches(y))
        have, want = picture.width / picture.height, w / h
        if have > want:
            picture.crop_left = picture.crop_right = (1 - want / have) / 2
        else:
            picture.crop_top = picture.crop_bottom = (1 - have / want) / 2
        picture.left, picture.top, picture.width, picture.height = (Inches(v) for v in (x, y, w, h))
        self.corner_free = x + w < W - .1
        picture._element.nvPicPr.cNvPr.set("descr", str(item.get("bildsuche")))
        if found[1] not in self.credits:
            self.credits.append(found[1])
        return True

    def decorate(self):
        """Ein wiederkehrendes Zeichen auf den Folien ohne Bild."""
        color, self.corner_free = mix(self.ground, self.accent, .9), self.motif != "kreis"
        if self.motif == "kante":
            self.box(W - .35, 0, .35, H, color)
        elif self.motif == "kreis":
            self.shape(MSO_SHAPE.OVAL, W - 2.3, H - 2.3, 4.2, 4.2, color)

    def foot(self, item, number):
        if source := str(item.get("quelle") or "").strip():
            self.write(f"Quelle: {source}"[:140], EDGE, 6.95, 9.5, .3, 11, self.soft)
            if source not in self.sources:
                self.sources.append(source)
        if not self.corner_free:
            return  # dort sitzt ein Bild oder der Kreis
        self.write(str(number), W - EDGE - 1, 6.95, 1, .3, 11, self.soft, align="right")

    # ----- Folienarten
    def make_titel(self, item):
        self.new(self.dark, item)
        half = self.photo(item, 7.35, 0, W - 7.35, H)
        width = 5.8 if half else 10.2
        if half:
            self.box(7.35 - .12, 0, .12, H, self.accent)
        else:
            self.decorate()
        self.title(item.get("titel"), EDGE, 1.0, width, 3.5, 58, "bottom")
        text = str(item.get("text") or "")
        self.write(text, EDGE, 4.85, width, 1.5, fit(text, width, 1.5, self.body, 24, 14), self.pop)

    def make_aussage(self, item):
        ground = self.accent if contrast(self.accent, self.dark) >= 4.5 or contrast(self.accent, self.pale) >= 4.5 else self.dark
        self.new(ground, item)
        self.ink = max((self.dark, self.pale), key=lambda c: contrast(c, ground))
        self.title(item.get("titel"), EDGE, 1.0, 11.2, 4.1, 60, "bottom")
        text = str(item.get("text") or "")
        self.write(text, EDGE, 5.4, 9.4, 1.3, fit(text, 9.4, 1.3, self.body, 22, 13), self.ink)

    def make_punkte(self, item):
        self.new(self.main, item)
        points = [p for p in item.get("punkte") or [] if p.get("kurz")][:6]
        if self.photo(item, W - 4.4, 0, 4.4, H):
            self.title(item.get("titel"), w=W - 4.4 - 2 * EDGE)
            self.rows(points, EDGE, 2.2, W - 4.4 - 2 * EDGE, 4.5)
        elif len(points) in (2, 3):
            self.title(item.get("titel"))
            self.columns(points, 2.2, 4.4)
        else:
            # Titel links, Punkte rechts
            self.title(item.get("titel"), EDGE, .85, 3.9, 4.6, 36)
            self.rows(points, 5.5, .9, W - 5.5 - EDGE, 5.75)

    def rows(self, points, x, y, w, h):
        step = h / max(1, len(points))
        heads = min(fit(str(p["kurz"]), w, .45, self.head, 24, 15) for p in points) if points else 20
        texts = min(fit(str(p.get("text") or "x"), w, step - .72, self.body, 18, 12) for p in points) if points else 16
        for i, point in enumerate(points):
            top = y + i * step
            if i:
                self.box(x, top - .11, w, .012, mix(self.ground, self.ink, .22))
            self.write(str(point["kurz"]), x, top, w, .45, heads, self.pop if contrast(self.pop, self.ground) >= 4.5 else self.ink, self.head, True)
            self.write(str(point.get("text") or ""), x, top + .5, w, step - .7, texts, self.ink)

    def columns(self, points, y, h):
        space, count = .35, len(points)
        w = (W - 2 * EDGE - space * (count - 1)) / count
        heads = min(fit(str(p["kurz"]), w - .7, 1.0, self.head, 26, 15) for p in points)
        texts = min(fit(str(p.get("text") or "x"), w - .7, h - 1.95, self.body, 22, 12) for p in points)
        for i, point in enumerate(points):
            x = EDGE + i * (w + space)
            self.box(x, y, w, h, self.panel)
            self.box(x, y, w, .09, self.accent)
            self.write(str(point["kurz"]), x + .35, y + .42, w - .7, 1.0, heads, self.ink, self.head, True)
            self.write(str(point.get("text") or ""), x + .35, y + 1.55, w - .7, h - 1.95, texts, self.ink, spacing=1.12)

    def make_vergleich(self, item):
        self.new(self.main, item)
        self.title(item.get("titel"))
        w, y, h = (W - 2 * EDGE - .4) / 2, 2.2, 4.5
        sides = [item.get(k) or {} for k in ("links", "rechts")]
        texts = min(fit([str(t) for t in s.get("punkte") or ["x"]], w - .9, h - 1.65, self.body, 21, 12, 1.2, .18) for s in sides)
        for i, side in enumerate(sides):
            x, color = EDGE + i * (w + .4), self.panel if i == 0 else (self.dark if self.ground != self.dark else self.pale)
            self.box(x, y, w, h, color)
            ink = max((self.dark, self.pale), key=lambda c: contrast(c, color))
            name = str(side.get("titel") or "")
            self.write(name, x + .45, y + .4, w - .9, .6, fit(name, w - .9, .6, self.head, 26, 15), readable(self.accent, color, 4.5) if i else ink, self.head, True)
            self.write([str(t) for t in side.get("punkte") or []], x + .45, y + 1.25, w - .9, h - 1.65, texts, ink, gap=13)

    def make_ablauf(self, item):
        self.new(self.main, item)
        self.title(item.get("titel"))
        points = [p for p in item.get("punkte") or [] if p.get("kurz")][:5]
        if not points:
            return
        step = (W - 2 * EDGE) / len(points)
        w = step - .35
        heads = min(fit(str(p["kurz"]), w, .95, self.head, 26, 13) for p in points)
        texts = min(fit(str(p.get("text") or "x"), w, 1.95, self.body, 21, 11) for p in points)
        self.box(EDGE + .3, 2.82, step * (len(points) - 1), .05, mix(self.ground, self.ink, .25))
        on = max((self.dark, self.pale), key=lambda c: contrast(c, self.accent))
        for i, point in enumerate(points):
            x = EDGE + i * step
            dot = self.shape(MSO_SHAPE.OVAL, x, 2.5, .68, .68, self.accent)
            self.write(str(i + 1), x, 2.5, .68, .68, 20, on, self.head, True, "middle", "center", shape=dot)
            self.write(str(point["kurz"]), x, 3.55, w, .95, heads, self.ink, self.head, True)
            self.write(str(point.get("text") or ""), x, 4.7, w, 1.95, texts, self.ink, spacing=1.1)

    def make_zahl(self, item):
        self.new(self.dark, item)
        value = str(item.get("zahl") or "")
        self.decorate()
        self.write(value, EDGE, 1.0, 10.6, 2.7, fit(value, 10.6, 2.7, self.head, 170, 40, 1.15), readable(self.accent, self.dark, 4.5), self.head, True, "bottom", spacing=.9)
        self.title(item.get("titel"), EDGE, 4.0, 9.8, 1.05, 32)
        text = str(item.get("text") or "")
        self.write(text, EDGE, 5.2, 8.9, 1.5, fit(text, 8.9, 1.5, self.body, 20, 12), self.soft, spacing=1.12)

    def make_diagramm(self, item):
        self.new(self.main, item)
        self.title(item.get("titel"))
        chart = item.get("diagramm") or {}
        pairs = [(str(k), float(v)) for k, v in zip(chart.get("kategorien") or [], chart.get("werte") or []) if isinstance(v, (int, float))][:12]
        text = str(item.get("text") or "")
        side = 3.5 if text else 0
        if text:
            self.box(W - EDGE - side, 2.3, .06, 4.2, self.accent)
            self.write(text, W - EDGE - side + .3, 2.3, side - .3, 4.2, fit(text, side - .3, 4.2, self.body, 22, 12), self.ink, spacing=1.14)
        if not pairs:
            return
        data = CategoryChartData()
        data.categories = [k for k, _ in pairs]
        unit = str(chart.get("einheit") or "").strip()
        data.add_series(unit or "Wert", [v for _, v in pairs])
        kind = {"balken": XL_CHART_TYPE.BAR_CLUSTERED, "linie": XL_CHART_TYPE.LINE_MARKERS, "ring": XL_CHART_TYPE.DOUGHNUT}.get(chart.get("form"), XL_CHART_TYPE.COLUMN_CLUSTERED)
        view = self.slide.shapes.add_chart(kind, Inches(EDGE), Inches(2.1), Inches(W - 2 * EDGE - side - (.4 if side else 0)), Inches(4.6), data).chart
        view.font.size, view.font.name, view.font.color.rgb = Pt(14), self.body, RGBColor.from_string(self.ink)
        view.has_title = False
        plot, series = view.plots[0], view.plots[0].series[0]
        plot.has_data_labels = True
        labels = plot.data_labels
        labels.font.size, labels.font.bold, labels.font.color.rgb = Pt(14), True, RGBColor.from_string(self.ink)
        labels.number_format_is_linked = False
        whole = all(v == int(v) for _, v in pairs)
        labels.number_format = ("#,##0" if whole else "#,##0.0") + (f'" {unit}"' if 0 < len(unit) <= 5 and '"' not in unit else "")
        if chart.get("form") == "ring":
            view.has_legend = True
            view.legend.position, view.legend.include_in_layout = XL_LEGEND_POSITION.RIGHT, False
            for i in range(len(pairs)):
                fill = series.points[i].format.fill
                fill.solid()
                shade = mix(self.accent, self.ink, i / max(1, len(pairs)) * .8)
                fill.fore_color.rgb = RGBColor.from_string(shade)
                label = series.points[i].data_label.font
                label.size, label.bold = Pt(14), True
                label.color.rgb = RGBColor.from_string(max((self.dark, self.pale), key=lambda c: contrast(c, shade)))
            return
        view.has_legend = False
        view.value_axis.visible = view.value_axis.has_major_gridlines = False
        view.value_axis.minimum_scale = 0 if min(v for _, v in pairs) >= 0 and chart.get("form") != "linie" else None
        view.category_axis.format.line.color.rgb = RGBColor.from_string(mix(self.ground, self.ink, .3))
        view.category_axis.tick_labels.font.size = Pt(14)
        if chart.get("form") == "linie":
            series.format.line.color.rgb, series.format.line.width, series.smooth = RGBColor.from_string(self.pop), Pt(3.5), False
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = RGBColor.from_string(self.pop)
            labels.position = XL_LABEL_POSITION.ABOVE
        else:
            plot.gap_width = 55
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = RGBColor.from_string(self.accent)
            labels.position = XL_LABEL_POSITION.OUTSIDE_END
            if chart.get("form") == "balken":
                view.category_axis.reverse_order = True

    def make_tabelle(self, item):
        self.new(self.main, item)
        self.title(item.get("titel"))
        columns = [str(c) for c in item.get("spalten") or []][:6]
        rows = [[str(c) for c in row][:len(columns)] for row in item.get("zeilen") or [] if row][:8]
        if not columns or not rows:
            return
        table = [columns] + [r + [""] * (len(columns) - len(r)) for r in rows]
        width, high = W - 2 * EDGE, min(4.5, .8 * len(table))
        weights = [min(34, max(9, max(len(r[i]) for r in table))) for i in range(len(columns))]
        widths = [width * w / sum(weights) for w in weights]
        size = min(fit(cell, widths[i] - .3, high / len(table) - .16, self.body, 18, 10) for r in table for i, cell in enumerate(r))
        y = 2.3
        for number, row in enumerate(table):
            x, h = EDGE, high / len(table)
            if number == 0:
                self.box(EDGE, y, width, h, self.dark if self.ground != self.dark else self.accent)
            elif number % 2 == 0:
                self.box(EDGE, y, width, h, self.panel)
            ink = max((self.dark, self.pale), key=lambda c: contrast(c, self.dark if self.ground != self.dark else self.accent)) if number == 0 else self.ink
            for i, cell in enumerate(row):
                self.write(cell, x + .15, y, widths[i] - .3, h, size, ink, bold=number == 0 or i == 0, anchor="middle")
                x += widths[i]
            y += h

    def make_bild(self, item):
        self.new(self.main, item)
        text = str(item.get("text") or "")
        if not self.photo(item, 0, 0, 6.9, H):
            self.decorate()
            self.title(item.get("titel"), EDGE, 1.0, 10.5, 2.4, 44, "bottom")
            self.write(text, EDGE, 3.8, 8.8, 2.8, fit(text, 8.8, 2.8, self.body, 24, 13), self.ink, spacing=1.15)
            return
        self.title(item.get("titel"), 7.6, .9, W - 7.6 - EDGE, 2.4, 36, "bottom")
        self.write(text, 7.6, 3.65, W - 7.6 - EDGE, 3.0, fit(text, W - 7.6 - EDGE, 3.0, self.body, 20, 12), self.ink, spacing=1.15)

    def make_zitat(self, item):
        self.new(self.dark, item)
        quote = "„" + str(item.get("text") or item.get("titel")).strip("„“”\"» «") + "“"
        self.title(quote, EDGE, 1.0, 11.0, 4.2, 44, "middle")
        self.box(EDGE, 5.6, .9, .07, self.accent)
        self.write(str(item.get("person") or ""), EDGE, 5.85, 10, .5, 20, self.pop)

    def make_schluss(self, item):
        self.new(self.dark, item)
        self.decorate()
        points = [str(p.get("kurz")) + ((" " if str(p["kurz"])[-1:] in "?!.:" else ": ") + str(p["text"]) if p.get("text") else "") for p in item.get("punkte") or [] if p.get("kurz")][:4]
        text = str(item.get("text") or "")
        points = points or ([text] if text else [])
        self.title(item.get("titel"), EDGE, .9, 10.6, 2.6 if points else 5, 52, "bottom")
        if points:
            self.box(EDGE, 3.95, .9, .07, self.accent)
            self.write(points, EDGE, 4.3, 9.6, 2.4, fit(points, 9.6, 2.4, self.body, 22, 12, 1.2, .14), self.ink, gap=10)

    def build(self, path: str) -> int:
        slides = [s for s in self.data.get("folien") or [] if isinstance(s, dict) and s.get("art") in KINDS]
        if not slides:
            raise ValueError("keine Folien")
        self.main = self.dark if self.night else self.pale
        for number, item in enumerate(slides, 1):
            getattr(self, f"make_{item['art']}")(item)
            if number > 1:
                self.foot(item, number)
        if self.credits or self.sources:
            self.new(self.main, {})
            self.title("Quellen und Bilder", largest=30)
            entries = self.sources + [f"Foto: {c}" for c in self.credits]
            self.write(entries, EDGE, 2.0, W - 2 * EDGE, 4.7, fit(entries, W - 2 * EDGE, 4.7, self.body, 14, 9, 1.2, .08), self.ink, gap=6)
        self.file.core_properties.title = str(self.data.get("titel") or "Präsentation")
        self.file.save(path)
        return len(self.file.slides)


def build(data: dict, path: str, photos: dict | None = None) -> int:
    """Praesentation schreiben. photos: {Suchwort: (Bilddaten, Nachweis)}, sonst wird gesucht."""
    if photos is None:
        wanted = list(dict.fromkeys(s.get("bildsuche") for s in data.get("folien") or [] if s.get("bildsuche") and s.get("art") in ("titel", "bild", "punkte")))[:5]
        photos = {query: found for query in wanted if (found := find_photo(query))}
    return Deck(data, photos).build(path)
