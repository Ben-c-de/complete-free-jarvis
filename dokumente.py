"""Jarvis - Praesentationen, Word-Dokumente, E-Mail-Entwuerfe und Dateien lesen."""

import os
import re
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


def write_mail(to: str, subject: str, text: str, files: list, path: str):
    """Entwurf mit Anhaengen als Datei. X-Unsent sagt Outlook: neue Nachricht, noch nicht verschickt."""
    import mimetypes
    from email.message import EmailMessage
    from email.policy import SMTP

    mail = EmailMessage(policy=SMTP)
    mail["X-Unsent"], mail["Subject"] = "1", re.sub(r"\s+", " ", subject)
    if to:
        mail["To"] = to
    mail.set_content(text)
    for file in files:
        main, _, sub = (mimetypes.guess_type(file)[0] or "application/octet-stream").partition("/")
        with open(file, "rb") as f:
            mail.add_attachment(f.read(), maintype=main, subtype=sub, filename=os.path.basename(file))
    with open(path, "wb") as f:
        f.write(mail.as_bytes())


def write_event(title: str, start: float, minutes: int, place: str, note: str, path: str):
    """Termin als Kalenderdatei. Eingetragen wird er erst, wenn der Nutzer ihn speichert."""
    import time

    def clean(text):
        return re.sub(r"([\\;,])", r"\\\1", str(text or "")).replace("\r", "").replace("\n", "\\n")
    stamp = lambda t: time.strftime("%Y%m%dT%H%M%S", time.localtime(t))
    utc = lambda t: time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(t))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jarvis//DE", "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{stamp(start)}-{int(time.time())}@jarvis",
             f"DTSTAMP:{utc(time.time())}", f"DTSTART:{utc(start)}", f"DTEND:{utc(start + minutes * 60)}", f"SUMMARY:{clean(title)}",
             f"LOCATION:{clean(place)}", f"DESCRIPTION:{clean(note)}", "END:VEVENT", "END:VCALENDAR", ""]
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines))


# ---------- PowerPoint aus dem kleinen Modell ----------
def simple_deck(data: dict) -> dict:
    """Schlichte Gliederung (kleines lokales Modell) in das Format von folien.py bringen."""
    slides = [s for s in data.get("folien") or [] if isinstance(s, dict) and s.get("titel")]
    if not slides:
        raise ValueError("keine Folien")
    title = str(data.get("titel") or "Präsentation")
    looks = [("10243E", "F5F9FC", "3FA9DC", "Georgia", "Segoe UI"), ("2B1B3D", "FBF6F9", "F07F4F", "Bahnschrift", "Corbel"),
             ("12382F", "F5F8F2", "D9A02B", "Constantia", "Candara"), ("3A1620", "FBF5F2", "3E9C98", "Trebuchet MS", "Calibri")]
    dark, pale, accent, head, body = looks[sum(map(ord, title)) % len(looks)]
    built = [{"art": "titel", "titel": title, "text": str(data.get("untertitel") or ""), "notiz": ""}]
    for item in slides:
        points = [str(p) for p in item.get("punkte") or []][:5]
        built.append({"art": "schluss" if item is slides[-1] else "punkte", "titel": str(item["titel"]), "notiz": str(item.get("notiz") or ""),
                      "punkte": [{"kurz": p} for p in points]})
    return {"titel": title, "design": {"dunkel": dark, "hell": pale, "akzent": accent, "schrift_titel": head, "schrift_text": body,
                                       "stimmung": "hell", "motiv": "kante"}, "folien": built}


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


INLINE = re.compile(r"\*\*(.+?)\*\*|(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)|`(.+?)`|\[([^\]]+)\]\((https?://[^)\s]+)\)")


def write_markdown(title: str, text: str, path: str, with_title: bool = True):
    """Text mit einfacher Markdown-Gliederung als gestaltetes Word-Dokument."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    section.top_margin = section.bottom_margin = Cm(2.3)
    ink = RGBColor(0x1B, 0x33, 0x55)
    for name, size, before, after in (("Normal", 11, 0, 8), ("Title", 26, 0, 14), ("Heading 1", 17, 18, 6), ("Heading 2", 13.5, 14, 4), ("Heading 3", 11.5, 10, 3)):
        style = doc.styles[name]
        style.font.name, style.font.size = "Calibri", Pt(size)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in list(fonts.attrib):
            if "heme" in key:
                del fonts.attrib[key]
        style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(before), Pt(after)
        if name != "Normal":
            style.font.color.rgb, style.font.bold = ink, True
    doc.styles["Normal"].paragraph_format.line_spacing = 1.15

    def fill(paragraph, line):
        end = 0
        for m in INLINE.finditer(line):
            paragraph.add_run(line[end:m.start()])
            run = paragraph.add_run(m[1] or m[2] or m[3] or (f"{m[4]} ({m[5]})" if m[4] != m[5] else m[4]))
            run.bold, run.italic = bool(m[1]) or None, bool(m[2]) or None
            if m[3]:
                run.font.name = "Consolas"
            end = m.end()
        paragraph.add_run(line[end:])
        return paragraph

    if with_title:
        doc.add_paragraph(title, style="Title")
    lines, i = text.replace("\r", "").split("\n"), 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        if re.match(r"^\s*\|.*\|\s*$", line):
            rows = [line]
            while i < len(lines) and re.match(r"^\s*\|.*\|\s*$", lines[i]):
                rows.append(lines[i])
                i += 1
            cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows if not re.fullmatch(r"[\s|:\-]+", row)]
            if not cells:
                continue
            table = doc.add_table(len(cells), max(map(len, cells)), style="Table Grid")
            for y, row in enumerate(cells):
                for x, cell in enumerate(row):
                    paragraph = fill(table.cell(y, x).paragraphs[0], cell)
                    paragraph.paragraph_format.space_after = Pt(3)
                    if y == 0:
                        for run in paragraph.runs:
                            run.bold = True
                        shade = OxmlElement("w:shd")
                        shade.set(qn("w:val"), "clear")
                        shade.set(qn("w:fill"), "E3EAF4")
                        table.cell(y, x)._tc.get_or_add_tcPr().append(shade)
            doc.add_paragraph()
        elif not line.strip() or re.fullmatch(r"\s*(?:-{3,}|\*{3,})\s*", line):
            continue
        elif m := re.match(r"^(#{1,6})\s+(.+)", line):
            if not (with_title and i <= 2 and m[2].strip() == title):
                doc.add_paragraph(re.sub(r"\*\*", "", m[2]), style=f"Heading {min(3, len(m[1]))}")
        elif m := re.match(r"^\s*[-*•]\s+(.+)", line):
            fill(doc.add_paragraph(style="List Bullet"), m[1]).paragraph_format.space_after = Pt(3)
        elif m := re.match(r"^\s*(\d+[.)])\s+(.+)", line):
            paragraph = fill(doc.add_paragraph(), f"{m[1]}\t{m[2]}")
            paragraph.paragraph_format.left_indent, paragraph.paragraph_format.first_line_indent = Cm(.9), Cm(-.9)
            paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(.9))
            paragraph.paragraph_format.space_after = Pt(3)
        else:
            paragraph = fill(doc.add_paragraph(), line.strip())
            # Direkt folgende Zeilen gehoeren dazu, z. B. eine Anschrift
            while i < len(lines) and lines[i].strip() and not re.match(r"^\s*(?:#{1,6}\s|[-*•]\s|\d+[.)]\s|\||-{3,})", lines[i]):
                paragraph.add_run().add_break()
                fill(paragraph, lines[i].strip())
                i += 1
    doc.core_properties.title = title
    doc.save(path)


# ---------- Excel ----------
def write_table(title: str, columns: list, rows: list, path: str):
    """Tabelle mit Kopfzeile, Filter und passenden Spaltenbreiten. Zellen mit = sind Formeln."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = re.sub(r"[\[\]:*?/\\]", " ", title)[:31].strip() or "Tabelle"
    sheet.append([str(c) for c in columns])
    for row in rows:
        # Formeln duerfen nichts nachladen oder starten
        sheet.append([f"'{c}" if isinstance(c, str) and c.startswith("=") and re.search(r"WEBSERVICE|HYPERLINK|IMPORT|\||\[", c, re.I) else c for c in row])
    for cell in sheet[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B3355")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i in range(1, len(columns) + 1):
        longest = max(len(str(sheet.cell(y, i).value or "")) for y in range(1, sheet.max_row + 1))
        sheet.column_dimensions[get_column_letter(i)].width = min(60, max(10, longest + 3))
        for y in range(2, sheet.max_row + 1):
            sheet.cell(y, i).alignment = Alignment(vertical="top", wrap_text=longest > 55)
            if isinstance(sheet.cell(y, i).value, float):
                sheet.cell(y, i).number_format = "#,##0.00"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{sheet.max_row}"
    book.save(path)


# ---------- Dateien lesen ----------
READABLE = (".txt", ".md", ".csv", ".log", ".html", ".json", ".docx", ".pptx", ".pdf", ".xlsx")


def read_file(path: str, limit: int = 6000, pages: int = 8) -> str:
    """Text einer Datei, hoechstens die ersten Seiten."""
    ending = os.path.splitext(path)[1].lower()
    if ending == ".pdf":
        from pypdf import PdfReader
        text = "\n".join((page.extract_text() or "") for page in PdfReader(path).pages[:pages])
    elif ending == ".docx":
        from docx import Document
        doc = Document(path)
        text = "\n".join([p.text for p in doc.paragraphs] + [" | ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows])
    elif ending == ".pptx":
        from pptx import Presentation
        text = "\n".join(s.text_frame.text for slide in Presentation(path).slides for s in slide.shapes if s.has_text_frame)
    elif ending == ".xlsx":
        from openpyxl import load_workbook
        book, rows = load_workbook(path, read_only=True, data_only=True), []
        for sheet in book.worksheets:
            rows.append(f"Blatt {sheet.title}")
            for row in sheet.iter_rows(max_row=400, values_only=True):
                if any(c is not None for c in row):
                    rows.append(" | ".join("" if c is None else str(c) for c in row))
        book.close()
        text = "\n".join(rows)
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
