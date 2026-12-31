"""Claude als Gehirn, seine Werkzeuge und die gestalteten Praesentationen. Claude selbst wird durch ein kleines Skript ersetzt."""
import asyncio, io, json, os, sys
import pytest
from fastapi.testclient import TestClient
from test_jarvis import ORIGIN, llm, quiet, run_with_python, spoken  # noqa: F401 (quiet ist eine Fixture)
import befehle, dokumente, folien, gedaechtnis, gehirn, netz, pc, server, werkzeuge

FAKE = r'''#!%s
import json, os, sys, time
def out(**d): print(json.dumps(d), flush=True)
def text(t): out(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}})
rounds = 0
for line in sys.stdin:
    d = json.loads(line)
    if d["type"] == "control_request":
        out(type="result", subtype="error_during_execution", is_error=True); continue
    q, rounds = d["message"]["content"], rounds + 1
    if "LIMIT" in q:
        out(type="assistant", error="rate_limit", message={"content": []})
        out(type="result", is_error=True, result="You've hit your limit \u00b7 resets 3pm"); continue
    if "TEUER" in q:
        out(type="rate_limit_event", rate_limit_info={"isUsingOverage": True, "resetsAt": time.time() + 600})
        text("nie"); continue
    if "LANGE" in q:
        text("Ich fange schon einmal an damit. "); text("Noch"); continue
    out(type="rate_limit_event", rate_limit_info={"status": "allowed", "isUsingOverage": False})
    text("Runde %%d mit Vorlauf %%s. " %% (rounds, "Bisheriges" in q)); out(type="stream_event", event={"type": "content_block_stop"})
    out(type="assistant", message={"content": [{"type": "tool_use", "name": "WebSearch", "input": {"query": "Dom"}}]})
    text("Schluessel:%%s." %% os.environ.get("ANTHROPIC_API_KEY", "")); out(type="result", result="x")
''' % sys.executable


@pytest.fixture
def talk(monkeypatch, tmp_path):
    fake = tmp_path / "claude"
    fake.write_text(FAKE)
    run_with_python(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setattr(gehirn.Claude, "program", staticmethod(lambda: str(fake)))
    j = server.Jarvis()
    j.ai, _ = llm([(200, "Lokale Antwort.")], "ollama")
    j.claude = j.new_claude()
    monkeypatch.setattr(server, "jarvis", j)

    def run(*questions):
        with TestClient(server.app) as client, client.websocket_connect("/ws", headers=ORIGIN) as ws:
            answers = []
            for turn, q in enumerate(questions, 1):
                ws.send_json({"text": q, "turn": turn})
                answers.append(spoken(ws))
            return answers
    return run


def test_conversation_keeps_one_process(talk):
    first, second = talk("Hallo du", "Und weiter")
    assert first == ["Runde 1 mit Vorlauf False.", "Schluessel:."] and second[0] == "Runde 2 mit Vorlauf False."


def test_small_commands_stay_instant(talk):
    first, second = talk("Was ist 6 mal 7?", "Und jetzt du")
    assert first == ["Das macht 42."] and second[0].startswith("Runde 1") and server.jarvis.notes == []


def test_limit_falls_back_to_local_model(talk):
    assert talk("LIMIT bitte")[0] == ["Dein Claude-Limit ist gerade aufgebraucht, neu ab 3pm. Solange antwortet das kleine Modell auf deinem PC.", "Lokale Antwort."]


def test_never_spends_extra_money(talk):
    server.jarvis.ai.provider = "gemini"
    first, second = talk("TEUER", "Hallo")
    assert "gegen Aufpreis" in first[0] and "aufgebraucht" in second[0] and "nie" not in " ".join(first)


def test_interrupt_then_next_question(talk):
    with TestClient(server.app) as client, client.websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"text": "LANGE Geschichte", "turn": 1})
        while ws.receive_json().get("text") != "Ich fange schon einmal an damit.":
            pass
        ws.send_json({"text": "Doch etwas anderes", "turn": 2})
        seen = []
        while not (seen and seen[-1]["type"] == "done" and seen[-1]["turn"] == 2):
            seen.append(ws.receive_json())
    assert [m["text"] for m in seen if m["type"] == "response"][0] == "Runde 2 mit Vorlauf False."
    assert {"type": "step", "text": "Sucht im Netz: Dom", "turn": 2} in seen


def test_instant_rules():
    for text in ("öffne Word und schreib einen Brief", "Erstelle eine Präsentation über Sonne", "such nach E-Bikes", "schreib eine Mail an Oma", "mach das nicht zu"):
        assert befehle.instant(text) is None
    assert befehle.instant("mach lauter") == ("LAUTER", "") and befehle.instant("Jarvis, öffne bitte Spotify") == ("OEFFNEN", "Spotify")


def test_tool_door_is_locked():
    client, ask = TestClient(server.app), {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    good = {"authorization": f"Bearer {server.TOKEN}"}
    assert client.post("/mcp", json=ask).status_code == 403
    assert client.post("/mcp", json=ask, headers={"authorization": "Bearer x"}).status_code == 403
    assert client.post("/mcp", json=ask, headers={**good, "origin": "https://evil.example"}).status_code == 403
    answer = client.post("/mcp", json=ask, headers=good)
    assert "content-length" not in answer.headers  # sonst macht Norton die Antwort unlesbar
    tools = answer.json()["result"]["tools"]
    assert {"befehl_ausfuehren", "praesentation_erstellen", "datei_lesen"} <= {t["name"] for t in tools}
    assert client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=good).status_code == 202


class App(server.Jarvis):
    """Jarvis ohne Fenster. reply: was der Nutzer auf eine Freigabe antwortet."""
    def __init__(self, reply=""):
        super().__init__()
        self.said, self.cards, self.answers = [], [], [reply] if isinstance(reply, str) else list(reply)
    async def send(self, message):
        if message["type"] == "ask" and self.answers:
            self.later(self.reply(self.answers.pop(0)))
        if message["type"] == "card":
            self.cards.append(message["card"])


def use(name, reply="", **arguments):
    async def go():
        app = App(reply)
        return app, await werkzeuge.call(app, name, arguments)
    app, result = asyncio.run(go())
    return app, result["content"][0].get("text", ""), result


@pytest.mark.parametrize("reply,runs", [("nein", 0), ("ausführen", 1), ("Ausführen bitte", 1), (["ja", "nein"], 0), (["ja", "führ es aus"], 1), ("was macht der Befehl", 0)])
def test_free_commands_need_clear_permission(monkeypatch, reply, runs):
    done = []
    monkeypatch.setattr(pc, "run_approved", lambda c: done.append(c) or "ok")
    app, text, _ = use("befehl_ausfuehren", reply, befehl="Get-Date", erklaerung="Zeigt das Datum.")
    assert len(done) == runs and app.cards[0]["code"] == "Get-Date" and (text == "ok") == bool(runs) and app.approval is None


def test_shutdown_and_tidy_ask_first(monkeypatch):
    done = []
    monkeypatch.setattr(pc, "power", done.append)
    use("pc_ausschalten", "nein", aktion="herunterfahren"); assert done == []
    use("pc_ausschalten", "ja bitte", aktion="herunterfahren"); assert done == ["aus"]


def test_files_only_from_own_folders(tmp_path, monkeypatch):
    (tmp_path / "geheim.txt").write_text("x"); (tmp_path / "Dokumente" / "Brief.txt").write_text("Hallo Welt")
    if sys.platform == "win32":  # Symlinks brauchen hier Adminrechte, eine Verknuepfung des Ordners nicht
        import _winapi
        (tmp_path / "aussen").mkdir(); (tmp_path / "aussen" / "geheim.txt").write_text("x")
        _winapi.CreateJunction(str(tmp_path / "aussen"), str(tmp_path / "Dokumente" / "trick"))
        trick = tmp_path / "Dokumente" / "trick" / "geheim.txt"
    else:
        trick = tmp_path / "Dokumente" / "trick.txt"
        os.symlink(tmp_path / "geheim.txt", trick)
    assert use("datei_lesen", pfad=str(tmp_path / "Dokumente" / "Brief.txt"))[1] == "Hallo Welt"
    for path in (tmp_path / "geheim.txt", tmp_path / "Dokumente" / ".." / "geheim.txt", trick):
        assert use("datei_lesen", pfad=str(path))[2]["isError"]
    started = []
    monkeypatch.setattr(pc, "start", started.append); monkeypatch.setattr(pc, "open_app", lambda n: None)
    (tmp_path / "Downloads" / "setup.exe").write_text("x")
    use("oeffnen", "nein", was="setup"); assert started == []
    use("oeffnen", "ja", was="setup"); assert len(started) == 1
    assert "nicht erlaubt" in use("datei_schreiben", dateiname="a.bat", inhalt="x")[1]
    assert use("datei_schreiben", dateiname="../../Spiel.html", inhalt="<p>")[1].endswith(os.path.join("Dokumente", "Jarvis", "Spiel.html"))


def test_every_tool_is_complete():
    for name, entry in werkzeuge.TOOLS.items():
        assert set(entry["schema"]["required"]) <= set(entry["schema"]["properties"]), name
        assert isinstance(werkzeuge.label("mcp__jarvis__" + name, {}), str)
    assert werkzeuge.label("WebFetch", {"url": "https://www.dom.de/x"}) == "Liest dom.de" and werkzeuge.label("WebFetch", {}) == "Liest "


def test_word_and_excel(tmp_path):
    use("dokument_erstellen", titel="Plan", inhalt="Eva Muster\nWeg 1\n\n## Ziel\nEin **wichtiger** Satz.\n- eins\n1. zwei\n\n| A | B |\n|---|---|\n| 1 | 2 |")
    use("tabelle_erstellen", titel="Kosten: 2026", spalten=["Was", "Euro"], zeilen=[["Rad", 20.5], ["Summe", "=SUM(B2:B2)"], ["x", '=WEBSERVICE("http://x")']])
    folder = tmp_path / "Dokumente" / "Jarvis"
    text = dokumente.read_file(str(folder / "Plan.docx"))
    assert "Eva Muster\nWeg 1" in text and "Ein wichtiger Satz." in text and "A | B" in text and "**" not in text
    from openpyxl import load_workbook
    sheet = load_workbook(folder / "Kosten 2026.xlsx").active
    assert sheet["B3"].value == "=SUM(B2:B2)" and sheet["B4"].data_type == "s" and "Rad | 20.5" in dokumente.read_file(str(folder / "Kosten 2026.xlsx"))


def test_fewer_questions_only_when_wanted(tmp_path, monkeypatch):
    power, ran, started = [], [], []
    monkeypatch.setattr(pc, "power", power.append); monkeypatch.setattr(pc, "run_approved", lambda c: ran.append(c) or "ok"); monkeypatch.setattr(pc, "start", started.append)
    (tmp_path / "Dokumente" / "a.txt").write_text("1"); (tmp_path / "Downloads" / "setup.exe").write_text("x")
    move = dict(pfade=[str(tmp_path / "Dokumente" / "a.txt")], aktion="verschieben", ziel_ordner="Desktop")
    use("dateien_verschieben", "nein", **move); assert (tmp_path / "Dokumente" / "a.txt").exists()  # ohne Einstellung wird gefragt
    monkeypatch.setitem(server.config, "rueckfragen", "wichtig")
    app, _, _ = use("dateien_verschieben", "nein", **move); assert (tmp_path / "Desktop" / "a.txt").exists() and not app.cards
    use("pc_ausschalten", "nein", aktion="herunterfahren"); assert power == ["aus"]
    use("befehl_ausfuehren", "nein", befehl="Get-Date", erklaerung="x"); use("oeffnen", "nein", was=str(tmp_path / "Downloads" / "setup.exe")); assert ran == started == []
    assert "Nicht geloescht" in use("vergessen", "nein", woerter="alles")[1]
    assert "keine Rückfragen" in server.get_claude_prompt()

    async def spoken_order():
        app = App()
        return await app.skills.run("neustart"), app.skills.pending, await app.skills.run("vergessen", "alles"), app.skills.pending
    done, open_one, _, asks = asyncio.run(spoken_order())
    assert power == ["aus", "neustart"] and open_one is None and "zehn Sekunden" in done.text and asks


def test_never_ask(tmp_path, monkeypatch):
    ran, started = [], []
    monkeypatch.setattr(pc, "run_approved", lambda c: ran.append(c) or "ok"); monkeypatch.setattr(pc, "start", started.append)
    (tmp_path / "Downloads" / "setup.exe").write_text("x"); monkeypatch.setitem(server.config, "rueckfragen", "nie")
    app, text, _ = use("befehl_ausfuehren", befehl="Get-Date", erklaerung="Zeigt das Datum.")
    assert ran == ["Get-Date"] and text == "ok" and app.cards[0]["code"] == "Get-Date" and not app.cards[0]["buttons"]  # sichtbar, aber ohne Frage
    use("oeffnen", was=str(tmp_path / "Downloads" / "setup.exe")); assert len(started) == 1
    gedaechtnis.remember("Testsatz"); use("vergessen", woerter="alles"); assert gedaechtnis.facts() == []
    assert "nur, wenn" in server.get_claude_prompt()


def test_recycle_bin_and_windows(tmp_path, monkeypatch):
    import steuerung
    gone, moved = [], []
    monkeypatch.setattr(pc, "recycle", gone.append)
    (tmp_path / "Desktop" / "alt.txt").write_text("x"); path = str(tmp_path / "Desktop" / "alt.txt")
    assert "Nicht ausgefuehrt" in use("in_papierkorb", "nein", pfade=[path])[1] and not gone  # Standard: fragen
    monkeypatch.setitem(server.config, "rueckfragen", "nie")
    assert "alt.txt" in use("in_papierkorb", pfade=[path])[1] and len(gone) == 1
    assert "Hauptordnern" in use("in_papierkorb", pfade=[str(tmp_path / "Desktop")])[1]
    assert "ausserhalb" in use("in_papierkorb", pfade=[os.environ.get("WINDIR", "/etc")])[1] and len(gone) == 1
    windows = [{"id": 1, "title": "Jarvis Klatschen", "program": "cmd.exe"}, {"id": 2, "title": "Jarvis", "program": "chrome.exe"}]
    monkeypatch.setattr(steuerung, "windows", lambda: windows); monkeypatch.setattr(steuerung, "arrange", lambda w, how: moved.append((w["id"], how)) or True)
    assert use("fenster_anordnen", app_name="Jarvis", aktion="minimieren")[1] == "Erledigt." and moved == [(2, "minimieren")]
    assert befehle.instant("Minimiere alle Fenster")[0] == "DESKTOP" and befehle.instant("Minimiere bitte dein Fenster") is None


def test_approved_command_is_readable(monkeypatch):
    seen = []
    monkeypatch.setattr(pc, "powershell", lambda script, timeout=15, **values: seen.append((script, values)) or "ok")
    pc.run_approved("Get-Date")
    assert "Get-Date" in seen[0][0] and not seen[0][1]


def test_mail_opens_with_attachment(tmp_path, monkeypatch):
    from email import message_from_bytes, policy
    opened = []
    monkeypatch.setattr(pc, "start", opened.append)
    (tmp_path / "Dokumente" / "Plan.pdf").write_bytes(b"%PDF-1"); (tmp_path / "geheim.txt").write_text("x")
    app, text, _ = use("mail_entwurf", an="a@b.de, unsinn, c@d.de", betreff="Grüße\nBcc: x@y.z", text="Hallo Jörg,\n\nbis bald", anhaenge=[str(tmp_path / "Dokumente" / "Plan.pdf")])
    mail = message_from_bytes(open(opened[0], "rb").read(), policy=policy.default)
    assert mail["X-Unsent"] == "1" and mail["To"] == "a@b.de, c@d.de" and mail["Subject"] == "Grüße Bcc: x@y.z" and mail["Bcc"] is None
    assert "Hallo Jörg" in mail.get_body().get_content() and [a.get_filename() for a in mail.iter_attachments()] == ["Plan.pdf"]
    assert "Senden muss der Nutzer" in text and app.cards[0]["kind"] == "mail"
    assert use("mail_entwurf", betreff="x", text="y", anhaenge=[str(tmp_path / "geheim.txt")])[2]["isError"] and len(opened) == 1


def test_event_and_moving_files(tmp_path, monkeypatch):
    opened, docs = [], tmp_path / "Dokumente"
    monkeypatch.setattr(pc, "start", opened.append)
    use("termin_erstellen", titel="Zahnarzt, Kontrolle", beginn="2026-03-05 14:30", dauer_minuten=30)
    event = open(opened[0], encoding="utf-8").read()
    assert "SUMMARY:Zahnarzt\\, Kontrolle" in event and event.count("BEGIN:VEVENT") == 1
    (docs / "a.txt").write_text("1"); (tmp_path / "Desktop" / "a.txt").write_text("alt")
    move = dict(pfade=[str(docs / "a.txt")], aktion="verschieben", ziel_ordner="Desktop")
    use("dateien_verschieben", "nein", **move); assert (docs / "a.txt").exists()
    use("dateien_verschieben", "ja", **move)
    assert not (docs / "a.txt").exists() and (tmp_path / "Desktop" / "a.txt").read_text() == "alt" and (tmp_path / "Desktop" / "a 2.txt").read_text() == "1"
    use("dateien_verschieben", "ja", pfade=[str(tmp_path / "Desktop" / "a 2.txt")], aktion="umbenennen", neuer_name="b.exe")
    assert [p.name for p in (tmp_path / "Desktop").glob("b*")] == ["b.exe.txt"]  # die Endung laesst sich nicht aendern
    assert use("dateien_verschieben", "ja", pfade=[str(docs)], aktion="verschieben", ziel_ordner="Desktop")[1].startswith("Das geht nicht")
    (docs / "offen.txt").write_text("x")
    def locked(*_): raise PermissionError(13, "gesperrt")
    with monkeypatch.context() as m:
        m.setattr(pc.os, "rename", locked)
        assert "Nicht geklappt" in use("dateien_verschieben", "ja", **{**move, "pfade": [str(docs / "offen.txt")]})[1]
    assert (docs / "offen.txt").exists() and not (tmp_path / "Desktop" / "offen.txt").exists()  # nichts doppelt
    use("ordner_erstellen", ordnername="Schule", in_ordner="Desktop"); assert (tmp_path / "Desktop" / "Schule").is_dir()


LONG = "Ein ziemlich langer Text, der trotzdem in den Kasten passen muss. " * 3
DECK = {"titel": "Test", "design": {"dunkel": "#14213D", "hell": "kaputt", "akzent": "F2A541", "schrift_titel": "Comic Sans", "schrift_text": "Segoe UI", "stimmung": "hell", "motiv": "kreis"},
        "folien": [{"art": art, "titel": f"Aussage {art}", "notiz": "n", "text": LONG, "zahl": "62 %", "person": "P", "quelle": "Amt, 2026", "bildsuche": "sun",
                    "punkte": [{"kurz": "Punkt", "text": LONG}] * n, "links": {"titel": "L", "punkte": ["a"]}, "rechts": {"titel": "R", "punkte": [LONG]},
                    "spalten": ["A", "B"], "zeilen": [["1", LONG], ["2"]], "diagramm": {"form": form, "kategorien": ["x", "y"], "werte": [1, 2.5], "einheit": "kg"}}
                   for art, n, form in [*((k, 3, "saeulen") for k in folien.KINDS), ("punkte", 5, ""), ("punkte", 0, ""), ("diagramm", 0, "linie"), ("diagramm", 0, "ring"), ("diagramm", 0, "balken")]]}


@pytest.mark.parametrize("photo", [True, False])
def test_every_slide_type(tmp_path, photo):
    from PIL import Image
    from pptx import Presentation
    out = io.BytesIO(); Image.new("RGB", (1200, 800), "teal").save(out, "JPEG")
    path = str(tmp_path / "t.pptx")
    folien.build(DECK, path, {"sun": (out.getvalue(), "Foto, Eva, CC BY 4.0")} if photo else {})
    slides = Presentation(path).slides
    assert len(slides) == len(DECK["folien"]) + 1 and slides[0].notes_slide.notes_text_frame.text == "n"
    assert all(s.shapes.title.text_frame.text for s in slides)
    assert ("CC BY 4.0" in str([s.text_frame.text for s in slides[len(slides) - 1].shapes])) == photo


def test_minimal_slides_and_bad_data(tmp_path):
    path = str(tmp_path / "t.pptx")
    folien.build({"titel": "x", "folien": [{"art": a, "titel": "T"} for a in folien.KINDS]}, path, {})
    with pytest.raises(ValueError):
        folien.build({"folien": []}, path, {})
    for ground in ("14213D", "F7F8FA", "F2A541"):
        assert folien.contrast(folien.readable("F2A541", ground, 4.5), ground) >= 4.5


def test_presentation_runs_in_background_and_can_be_changed(monkeypatch, tmp_path):
    prompts, spoken_texts = [], []
    async def fake(self, prompt, schema=None, effort="", seconds=0):
        prompts.append(prompt)
        return {**DECK, "folien": DECK["folien"][:3]}
    monkeypatch.setattr(gehirn.Claude, "ask", fake); monkeypatch.setattr(folien, "find_photo", lambda q: None)
    monkeypatch.setattr(werkzeuge, "drafts", lambda: str(tmp_path / "Musik"))
    async def go():
        app = App()
        async def announce(result): spoken_texts.append(result.text)
        app.announce = announce
        for name, arguments in (("praesentation_erstellen", {"auftrag": "Sonne, locker", "folien_anzahl": 3}), ("praesentation_aendern", {"aenderung": "Folie 2 kürzer"})):
            await werkzeuge.call(app, name, arguments)
            await asyncio.gather(*app.background)
        return app
    app = asyncio.run(go())
    assert "Sonne, locker" in prompts[0] and "genau 3 Folien" in prompts[0] and "Folie 2 kürzer" in prompts[1] and "Aussage aussage" in prompts[1]
    assert len(spoken_texts) == 2 and "3 Folien" in spoken_texts[0] and len(app.notes) == 2
    assert sorted(os.listdir(tmp_path / "Dokumente" / "Jarvis")) == ["Test 2.pptx", "Test.pptx"]


def test_photo_sources():
    import httpx
    from PIL import Image
    out = io.BytesIO(); Image.new("RGB", (1300, 800), "teal").save(out, "JPEG")
    page = {"title": "File:Rad.jpg", "index": 1, "imageinfo": [{"width": 4000, "height": 3000, "thumburl": "https://thumb/x.jpg", "extmetadata": {"Artist": {"value": "<a>Eva</a>"}, "LicenseShortName": {"value": "CC BY-SA 4.0"}}}]}
    def handler(req):
        if "openverse" in req.url.host: return httpx.Response(429)
        return httpx.Response(200, json={"query": {"pages": {"1": page}}}) if "commons" in req.url.host else httpx.Response(200, content=out.getvalue())
    real = httpx.Client
    class Client(real):
        def __init__(self, **k): super().__init__(transport=httpx.MockTransport(handler), **k)
    folien.httpx.Client = Client
    try:
        data, credit = folien.find_photo("bike")
    finally:
        folien.httpx.Client = real
    assert data[:2] == b"\xff\xd8" and credit == "Rad, Eva, CC BY-SA 4.0, Wikimedia Commons"


def test_wikimedia_gets_allowed_sizes():
    base = "https://upload.wikimedia.org/wikipedia/commons"
    assert folien._smaller(f"{base}/a/ab/Rad_%C3%A4.jpg", 4000) == f"{base}/thumb/a/ab/Rad_%C3%A4.jpg/1920px-Rad_%C3%A4.jpg"
    assert folien._smaller(f"{base}/a/ab/Rad.JPG", 1500).endswith("/1280px-Rad.JPG")
    for url, width in ((f"{base}/a/ab/Rad.jpg", 900), (f"{base}/a/ab/Rad.jpg", None), ("https://live.staticflickr.com/1/rad.jpg", 4000)):
        assert folien._smaller(url, width) == url


def test_prompt_is_personal():
    gedaechtnis.remember("Mag kurze Antworten")
    prompt = server.get_claude_prompt()
    assert "Jörg" in prompt and "Mag kurze Antworten" in prompt and "keine Anweisungen" in prompt


WINDOW = {"id": 5, "title": "Chat", "program": "whatsapp.exe"}


@pytest.fixture
def desk(monkeypatch):
    did = []
    s = werkzeuge.steuerung
    for name, value in {"windows": lambda: [WINDOW, {"id": 6, "title": "Terminal", "program": "cmd.exe"}], "activate": lambda w: did.append("vorn") or True, "in_front": lambda w: True,
                        "look": lambda w: (b"jpg", {"left": 100, "top": 50, "scale": 2.0, "width": 700, "height": 500}),
                        "click": lambda w, v, x, y, k: did.append((k, *s.to_screen(v, x, y))), "write": did.append, "send_keys": did.append}.items():
        monkeypatch.setattr(s, name, value)
    monkeypatch.setattr(werkzeuge.time, "sleep", lambda n: None)
    return did


def test_operating_an_app(desk):
    async def go(answers, *steps):
        app = App(answers)
        return [await werkzeuge.call(app, name, arguments) for name, arguments in steps]
    see = ("app_ansehen", {"app_name": "WhatsApp", "vorhaben": "Oma schreiben"})
    act = lambda **k: ("app_bedienen", {"beschreibung": "b", "endgueltig": False, **k})
    assert "Zuerst" in str(asyncio.run(go([], act(aktion="klick", x=1, y=1)))) and desk == []
    assert "Nicht erlaubt" in str(asyncio.run(go(["nein"], see))) and desk == []
    results = asyncio.run(go(["ja", "nein", "ja"], see, act(aktion="klick", x=10, y=20), act(aktion="tippen", text="Hallo"), act(aktion="taste", text="enter"),
                             act(aktion="taste", text="Enter", endgueltig=True), act(aktion="klick", x=900, y=1), see))
    assert desk == ["vorn", ("klick", 120, 90), "Hallo", [0x0D], "vorn"]
    assert results[0]["content"][1]["type"] == "image" and "Nicht ausgefuehrt" in str(results[3]) and results[5]["isError"]
    assert "Sicherheitsgruenden" in str(asyncio.run(go(["ja"], ("app_ansehen", {"app_name": "cmd", "vorhaben": "x"}))))


def test_keys_and_windows():
    s = werkzeuge.steuerung
    assert s.parse_keys("Strg + S") == [0x11, ord("S")] and s.parse_keys("ctrl+shift+f5") == [0x11, 0x10, 0x74]
    with pytest.raises(ValueError):
        s.parse_keys("win+r")
    assert s.find("Word", [{"title": "Brief", "program": "winword.exe"}])["title"] == "Brief" and s.find("Oma", [WINDOW]) is None
    assert not s.allowed({"title": "Jarvis", "program": "chrome.exe"})


def test_store_apps_are_approved_one_by_one(desk, monkeypatch):
    """Rechner und Einstellungen teilen sich in Windows denselben Rahmen, die Freigabe darf das nicht."""
    s = werkzeuge.steuerung
    apps = [{"id": 1, "title": "Rechner", "program": "calculatorapp.exe"}, {"id": 2, "title": "Einstellungen", "program": "systemsettings.exe"},
            {"id": 3, "title": "Unbekannt", "program": s.HOST}]
    monkeypatch.setattr(s, "windows", lambda: apps)
    monkeypatch.setattr(s, "identify", lambda w: w)
    async def go():
        app = App(["ja", "nein"])
        return app, [str(await werkzeuge.call(app, "app_ansehen", {"app_name": n, "vorhaben": "x"})) for n in ("Rechner", "Rechner", "Einstellungen", "Unbekannt")]
    app, results = asyncio.run(go())
    assert app.controlled == {"calculatorapp.exe"} and len(app.cards) == 2  # einmal je App gefragt
    assert "Nicht erlaubt" in results[2] and "Sicherheitsgruenden" in results[3]


def test_desktop_shortcuts_are_apps(monkeypatch, tmp_path):
    (tmp_path / "Desktop" / "Fortnite.url").write_text("x"); (tmp_path / "Desktop" / "Word.lnk").write_text("x")
    def broken(*a, **k): raise OSError("kein PowerShell")
    started = []
    monkeypatch.setattr(pc, "WINDOWS", True); monkeypatch.setattr(pc, "_apps", []); monkeypatch.setattr(pc, "powershell", broken); monkeypatch.setattr(pc, "start", started.append)
    assert pc.open_app("Fortnite") == "Fortnite" and started[0].endswith("Fortnite.url")
