"""Jarvis - Praesentationen, Word-Dokumente, E-Mail-Entwuerfe und Dateien lesen."""

import os
from urllib.parse import quote, urlencode

TEXT = {"type": "string"}
LIST = {"type": "array", "items": TEXT}


def form(**fields) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields)}


DECK = form(titel=TEXT, untertitel=TEXT, folien={"type": "array", "items": form(titel=TEXT, punkte=LIST, notiz=TEXT)})
DOCUMENT = form(titel=TEXT, abschnitte={"type": "array", "items": form(ueberschrift=TEXT, absaetze=LIST)})
MAIL = form(betreff=TEXT, text=TEXT)


def deck_prompt(wish: str, slides: int) -> str:
    return (f"Auftrag: {wish}\n\nSchreibe den Inhalt einer deutschen Praesentation mit genau {slides} Folien. "
            "Jede Folie: ein Titel, der die Kernaussage nennt (hoechstens 8 Woerter), 3 bis 4 konkrete Punkte (je hoechstens 14 Woerter) "
            "und eine Notiz mit 2 Saetzen, die man dazu frei sprechen kann. Beginne mit dem Thema selbst, ende mit einem Fazit. "
            "Keine Floskeln, keine erfundenen Zahlen oder Quellen, keine Sternchen. "
            'Antworte nur als JSON: {"titel":"","untertitel":"","folien":[{"titel":"","punkte":[""],"notiz":""}]}')


def document_prompt(wish: str) -> str:
    return (f"Auftrag: {wish}\n\nSchreibe das fertige deutsche Dokument. Bei einem Brief: genau ein Abschnitt mit leerer Ueberschrift, "
            "mit Anrede und Gruss. Sonst 3 bis 6 Abschnitte mit Ueberschrift und je 1 bis 3 Absaetzen. Erfinde keine Fakten, Namen oder Zahlen: "
            "schreibe stattdessen einen Platzhalter in runden Klammern. Keine Sternchen. "
            'Antworte nur als JSON: {"titel":"","abschnitte":[{"ueberschrift":"","absaetze":[""]}]}')


def mail_prompt(wish: str, sender: str) -> str:
    return (f"Auftrag: {wish}\n\nSchreibe diese E-Mail auf Deutsch, natuerlich und auf den Punkt. Freunde und Familie duzen, sonst siezen. "
            f"Mit Anrede, Absaetzen und Gruss von {sender}. Erfinde keine Fakten: fehlt etwas, schreibe einen Platzhalter in runden Klammern. "
            'Antworte nur als JSON: {"betreff":"","text":""}')


def mail_links(to: str, subject: str, text: str) -> tuple[str, str]:
    """Adressen, die den fertigen Entwurf im Mailprogramm oder in Gmail oeffnen."""
    program = f"mailto:{quote(to, safe='@')}?subject={quote(subject)}&body={quote(text.replace(chr(10), chr(13) + chr(10)))}"
    gmail = "https://mail.google.com/mail/?" + urlencode({"view": "cm", "fs": "1", "to": to, "su": subject, "body": text}, quote_via=quote)
    return program, gmail


# ---------- PowerPoint ----------
THEMES = [("10243E", "4FC3F7", "EAF4FB"), ("2B1B3D", "FF9E6D", "F8F0F4"), ("12382F", "F2C14E", "EEF5EF"), ("3A1620", "7CC6C3", "FAF1EF")]


def write_deck(data: dict, path: str) -> int:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt

    title = str(data.get("titel") or "Präsentation")
    slides = [s for s in data.get("folien") or [] if isinstance(s, dict) and s.get("titel")]
    if not slides:
        raise ValueError("keine Folien")
    dark, accent, light = (RGBColor.from_string(c) for c in THEMES[sum(map(ord, title)) % len(THEMES)])
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    title_layout, content_layout = deck.slide_layouts[0], deck.slide_layouts[1]

    def paint(slide, color):
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = color

    def place(shape, left, top, width, height):
        shape.left, shape.top, shape.width, shape.height = (Inches(v) for v in (left, top, width, height))

    def write(shape, paragraphs, size, color, bold=False, gap=0):
        frame = shape.text_frame
        frame.word_wrap = True
        for i, text in enumerate(paragraphs):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.space_after = Pt(gap)
            run = p.add_run()
            run.text = str(text)
            run.font.size, run.font.bold, run.font.name, run.font.color.rgb = Pt(size), bold, "Segoe UI", color

    def bar(slide, left, top, width, height):
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *(Inches(v) for v in (left, top, width, height)))
        shape.fill.solid()
        shape.fill.fore_color.rgb = accent
        shape.line.fill.background()
        shape.shadow.inherit = False

    cover = deck.slides.add_slide(title_layout)
    paint(cover, dark)
    bar(cover, 0, 0, 0.35, 7.5)
    place(cover.shapes.title, 1.2, 1.7, 10.8, 2.6)
    cover.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.BOTTOM
    write(cover.shapes.title, [title], 48 if len(title) < 45 else 38, light, True)
    place(cover.placeholders[1], 1.2, 4.5, 10.8, 1.4)
    write(cover.placeholders[1], [data.get("untertitel") or ""], 22, accent)

    for number, item in enumerate(slides, 1):
        last = number == len(slides)
        ground, ink = (dark, light) if last else (light, dark)
        points = [str(p) for p in (item.get("punkte") or [])][:6]
        slide = deck.slides.add_slide(content_layout)
        paint(slide, ground)
        # Titel links, Punkte rechts: gut lesbar und nicht die uebliche Standardfolie
        place(slide.shapes.title, 0.8, 0.9, 4.3, 5.2)
        slide.shapes.title.text_frame.vertical_anchor = MSO_ANCHOR.TOP
        write(slide.shapes.title, [item["titel"]], 32 if len(str(item["titel"])) < 50 else 26, ink, True)
        bar(slide, 5.55, 0.95, 0.06, 5.6)
        body = slide.placeholders[1]
        place(body, 6.0, 0.85, 6.5, 5.8)
        body.text_frame.vertical_anchor = MSO_ANCHOR.TOP
        write(body, points, 28 if sum(map(len, points)) < 210 else 22 if sum(map(len, points)) < 380 else 18, ink, gap=22)
        box = slide.shapes.add_textbox(*(Inches(v) for v in (0.8, 6.6, 2, 0.4)))
        write(box, [f"{number} von {len(slides)}"], 12, ink)
        slide.notes_slide.notes_text_frame.text = str(item.get("notiz") or "")
        for shape in (slide.shapes.title, body):
            for p in shape.text_frame.paragraphs:
                p.alignment = PP_ALIGN.LEFT
    for shape in (cover.shapes.title, cover.placeholders[1]):
        for p in shape.text_frame.paragraphs:
            p.alignment = PP_ALIGN.LEFT
    deck.save(path)
    return len(slides) + 1


# ---------- Word ----------
def write_document(data: dict, path: str):
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor

    parts = [a for a in data.get("abschnitte") or [] if isinstance(a, dict) and a.get("absaetze")]
    if not parts:
        raise ValueError("kein Text")
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.paragraph_format.space_after, normal.paragraph_format.line_spacing = Pt(8), 1.15
    for name, size in (("Title", 26), ("Heading 1", 15)):
        doc.styles[name].font.size, doc.styles[name].font.color.rgb = Pt(size), RGBColor(0x10, 0x24, 0x3E)
    doc.add_paragraph(str(data.get("titel") or "Dokument"), style="Title")
    for part in parts:
        if part.get("ueberschrift"):
            doc.add_paragraph(str(part["ueberschrift"]), style="Heading 1")
        texts = part["absaetze"]
        for text in texts if isinstance(texts, list) else [texts]:
            doc.add_paragraph(str(text))
    doc.save(path)


# ---------- Dateien lesen ----------
READABLE = (".txt", ".md", ".csv", ".log", ".docx", ".pptx", ".pdf")


def read_file(path: str, limit: int = 6000) -> str:
    """Text einer Datei, hoechstens die ersten Seiten."""
    ending = os.path.splitext(path)[1].lower()
    if ending == ".pdf":
        from pypdf import PdfReader
        text = "\n".join((page.extract_text() or "") for page in PdfReader(path).pages[:8])
    elif ending == ".docx":
        from docx import Document
        text = "\n".join(p.text for p in Document(path).paragraphs)
    elif ending == ".pptx":
        from pptx import Presentation
        text = "\n".join(s.text_frame.text for slide in Presentation(path).slides for s in slide.shapes if s.has_text_frame)
    elif ending in READABLE:
        with open(path, "rb") as f:
            raw = f.read(limit * 4)
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            # Am Ende abgeschnittenes Zeichen oder alte Windows-Kodierung
            text = raw[:e.start].decode("utf-8-sig") if e.start > len(raw) - 4 else raw.decode("cp1252", "replace")
    else:
        return ""
    return text.strip()[:limit]
