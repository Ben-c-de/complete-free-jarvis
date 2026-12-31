import asyncio, io, json, os, sys, tempfile, time, zipfile
import httpx, pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = os.path.join(tempfile.mkdtemp(), "config.json")
with open(cfg, "w", encoding="utf-8-sig") as f:
    json.dump({"llm_provider": "ollama", "tts_provider": "browser", "user_name": "Jörg", "city": "Köln"}, f, ensure_ascii=False)
os.environ["JARVIS_CONFIG"] = cfg
os.environ["JARVIS_MEMORY"] = os.path.join(os.path.dirname(cfg), "gedaechtnis.json")
import aktualisieren, befehle, dokumente, gedaechtnis, netz, pc, screen_capture, server, tts
from llm import LLM, LLMError

ORIGIN = {"origin": "http://localhost:8340"}


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "get_weather", lambda c: None)
    monkeypatch.setattr(befehle, "get_weather", lambda c: {"temp": 4, "feels_like": 1, "description": "bedeckt", "today": "a", "tomorrow": "Regen, 2 bis 5 Grad"})
    monkeypatch.setattr(pc, "folder", lambda n: str(tmp_path / n))
    monkeypatch.setattr(pc, "outlook", lambda: None)
    monkeypatch.setattr(pc, "start", lambda path: None)  # im Test nichts wirklich oeffnen
    for name in pc.FOLDER_KEYS:
        (tmp_path / name).mkdir()
    gedaechtnis.forget("alles")
    for number in gedaechtnis.reminders():
        gedaechtnis.drop_reminder(number)


def llm(replies, provider="gemini"):
    seen = []
    def handler(req):
        body = json.loads(req.content or b"{}")
        if req.method == "GET" or body.get("stream") is False:  # Modelle zaehlen, aufwaermen
            return httpx.Response(200, json={"models": []})
        seen.append(body)
        code, text = replies.pop(0)
        if code != 200:
            return httpx.Response(code, json={"error": text})
        parts = [text[i:i + 3] for i in range(0, len(text), 3)]
        if provider == "ollama":
            return httpx.Response(200, text="".join(json.dumps({"message": {"content": p}}) + "\n" for p in parts) +
                                  json.dumps({"done": True, "eval_count": 50, "eval_duration": 2_000_000_000}))
        lines = [json.dumps({"choices": [{"delta": {"content": p}}]}) for p in parts] + ["[DONE]"]
        return httpx.Response(200, text="".join(f"data: {l}\n\n" for l in lines))
    obj = LLM({"llm_provider": provider, "gemini_api_key": "k"}, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return obj, seen


def spoken(ws, cards=None):
    """Alles Gesprochene bis Jarvis fertig ist."""
    texts = []
    while (msg := ws.receive_json())["type"] != "done":
        if msg["type"] == "response":
            texts.append(msg["text"])
        if msg["type"] == "card" and cards is not None:
            cards.append(msg["card"])
    return texts


def connect(monkeypatch, replies):
    ai, seen = llm(replies, "ollama")
    j = server.Jarvis()
    j.ai = ai
    monkeypatch.setattr(server, "jarvis", j)
    return TestClient(server.app).websocket_connect("/ws", headers=ORIGIN), seen


def talk(monkeypatch, replies, text, cards=None):
    connection, seen = connect(monkeypatch, replies)
    with connection as ws:
        ws.send_json({"text": text, "turn": 1})
        return spoken(ws, cards), seen


def test_fallback_model_on_quota():
    ai, seen = llm([(429, "quota"), (200, "Hallo")])
    assert asyncio.run(ai.ask([{"role": "user", "content": "x"}], "sys")) == "Hallo"
    assert seen[0]["model"] != seen[1]["model"] and seen[0]["messages"][0]["role"] == "system"


@pytest.mark.parametrize("replies,word", [([(429, "q")] * 2, "Kontingent"), ([(400, "API key not valid")], "Schluessel")])
def test_errors_are_readable(replies, word):
    ai, _ = llm(replies)
    with pytest.raises(LLMError, match=word):
        asyncio.run(ai.ask([{"role": "user", "content": "x"}]))


def test_prompt():
    prompt = server.get_system_prompt()
    assert "Jörg" in prompt and "planen" not in prompt and len(prompt) < 2300
    for name in server.MODEL_ACTIONS:
        assert name in server.jarvis.skills.names()


def test_every_rule_has_a_skill():
    assert {name for name, _ in befehle.RULES} <= server.jarvis.skills.names()


ROUTES = {
    "Jarvis, öffne bitte den Rechner": ("OEFFNEN", "den Rechner"), "Kannst du mir mal Spotify öffnen?": ("OEFFNEN", "Spotify"),
    "mach Word auf": ("OEFFNEN", "Word"), "starte Minecraft": ("OEFFNEN", "Minecraft"), "öffne powerpoint": ("OEFFNEN", "powerpoint"),
    "öffne meine Präsentation": ("OEFFNEN", "meine Präsentation"), "schließ Chrome": ("SCHLIESSEN", "Chrome"), "mach Spotify zu": ("SCHLIESSEN", "Spotify"),
    "Wie spät ist es?": ("UHR", ""), "Was ist 17 mal 23?": ("RECHNEN", "17 mal 23"), "wie viel ist 15 prozent von 80": ("RECHNEN", "15 prozent von 80"),
    "Was liegt auf meinem Desktop?": ("LISTE", "Desktop"), "räum meine Downloads auf": ("AUFRAEUMEN", "Downloads"),
    "Lautstärke auf 30": ("LAUTSTAERKE", "30"), "mach lauter": ("LAUTER", ""), "mach die Musik leiser": ("LEISER", ""), "nächstes Lied": ("NAECHSTES", ""),
    "mach die Musik aus": ("PAUSE", ""), "spiel Lofi auf YouTube": ("SPIELEN", "Lofi auf YouTube"), "mach einen Screenshot": ("FOTO", ""),
    "was siehst du auf meinem Bildschirm": ("BILDSCHIRM", ""), "Such nach den besten E-Bikes": ("SUCHE", "den besten E-Bikes"),
    "such im Internet nach Hotels in Rom": ("SUCHE", "im Internet nach Hotels in Rom"), "such die Datei Rechnung Mai": ("DATEI", "Rechnung Mai"),
    "wo ist das PDF Mietvertrag": ("DATEI", "Mietvertrag"), "merk dir, dass ich Vegetarier bin": ("MERKEN", "ich Vegetarier bin"),
    "vergiss Vegetarier": ("VERGESSEN", "Vegetarier"), "notiere Milch kaufen": ("NOTIZ", "Milch kaufen"), "was gibt es Neues?": ("NEWS", ""),
    "fahr den PC runter": ("AUSSCHALTEN", ""), "starte den Computer neu": ("NEUSTART", ""), "sperr den PC": ("SPERREN", ""),
    "wie geht es dem PC": ("ZUSTAND", ""), "Stopp!": ("STILL", ""), "erstell einen Ordner namens Ideen": ("ORDNER", "Ideen"),
    "Erstelle einen Ordner auf dem Desktop namens Ideen": ("ORDNER", "Ideen"), "mach das rückgängig": ("ZURUECK", ""), "was kannst du alles?": ("HILFE", ""),
    "lies die Datei Bewerbung vor": ("LESEN", "Bewerbung"), "wie komme ich zum Kölner Dom": ("ROUTE", "Kölner Dom"),
    "fass die Datei Vertrag zusammen": ("LESEN", "Vertrag"), "lösch den Timer": ("TIMER_WEG", ""), "Brauche ich heute einen Regenschirm": ("WETTER", "Brauche ich heute einen Regenschirm"),
    "schreib mir auf Eier kaufen": ("NOTIZ", "Eier kaufen"), "mach das Fenster zu": ("SCHLIESSEN", "das Fenster"), "zeig mir meinen Desktop": ("DESKTOP", ""),
}


@pytest.mark.parametrize("text,expected", ROUTES.items())
def test_route(text, expected):
    assert befehle.route(text) == expected


@pytest.mark.parametrize("text,name", {
    "Schreib eine Mail an Oma, dass ich Sonntag komme": "MAIL", "Erstelle eine Präsentation über Solarenergie mit 6 Folien": "PRAESENTATION",
    "kannst du mir einen Brief an den Vermieter schreiben": "DOKUMENT", "Frag Claude, wie ich eine Firma gründe": "KI", "frag chat gpt nach einem Logo": "KI",
    "Erinnere mich in 10 Minuten an die Pizza": "TIMER", "stell einen Timer auf fünf Minuten": "TIMER", "weck mich um 7 Uhr": "TIMER",
    "Wie wird das Wetter morgen in Hamburg?": "WETTER"}.items())
def test_route_with_whole_sentence(text, name):
    assert befehle.route(text)[0] == name


@pytest.mark.parametrize("text", ["Wie kann ich ein Konto eröffnen", "Warum ist der Himmel blau?", "Erzähl mir einen Witz", "Wer war Einstein?",
                                  "Was hältst du von meiner Idee, ein Café zu starten", "Ich habe heute schlecht geschlafen", "Erklär mir Quantenphysik",
                                  "Übersetze guten Morgen ins Spanische", "Was ist ein Computer", "Welche Musik magst du", "Hallo Jarvis, wie geht es dir?",
                                  "Wie schreibt man eine gute Bewerbung", "Was macht ein gutes Konzept aus"])
def test_questions_go_to_the_model(text):
    assert befehle.route(text) is None


def test_time_and_math():
    base = time.mktime((2026, 5, 4, 10, 0, 0, 0, 0, -1))
    assert befehle.parse_time("erinnere mich in 10 Minuten an die Pizza", base) == (600, "Pizza")
    assert befehle.parse_time("timer auf eine halbe Stunde", base)[0] == 1800
    assert befehle.parse_time("stell einen Timer auf fünf Minuten", base) == (300, "")
    assert befehle.parse_time("weck mich um 7 Uhr", base)[0] == 21 * 3600
    assert befehle.parse_time("erinnere mich um 18:30 Uhr daran, dass ich Oma anrufe", base) == (8.5 * 3600, "ich Oma anrufe")
    assert befehle.parse_time("erinnere mich an 3 Dinge", base) is None
    assert [befehle.calculate(t) for t in ("17 mal 23", "15 prozent von 80", "1.200 + 3,5", "10 durch 4", "2 hoch 10")] == ["391", "12", "1.203,5", "2,5", "1.024"]
    with pytest.raises(ValueError):
        befehle.calculate("9 hoch 9 hoch 9")


def test_instant_command_skips_the_model(monkeypatch):
    texts, seen = talk(monkeypatch, [], "Was ist 6 mal 7?")
    assert texts == ["Das macht 42."] and seen == []


def test_chat(monkeypatch):
    texts, seen = talk(monkeypatch, [(200, "**Guten** Tag, Sir.")], "Hallo")
    assert texts == ["Guten Tag, Sir."] and seen[0]["options"]["num_ctx"] == 4096


def test_error_is_spoken_and_connection_survives(monkeypatch):
    connection, _ = connect(monkeypatch, [(500, "x"), (200, "Da bin ich.")])
    with connection as ws:
        ws.send_json({"text": "a"}); assert "500" in spoken(ws)[0]
        ws.send_json({"text": "b"}); assert spoken(ws) == ["Da bin ich."]


def test_unknown_think_switch(monkeypatch):
    texts, seen = talk(monkeypatch, [(400, "think is not supported"), (200, "Geht doch auch so.")], "Hallo")
    assert texts == ["Geht doch auch so."] and "think" not in seen[1]


HITS = [{"title": "Dom", "url": "https://dom.de/x", "text": "157 Meter"}]


def test_search_without_browser(monkeypatch):
    async def fake(q): return "Inhalt " + q, HITS
    monkeypatch.setattr(netz, "search", fake)
    opened, cards = [], []
    monkeypatch.setattr(netz.webbrowser, "open", opened.append)
    texts, seen = talk(monkeypatch, [(200, "Ich schlage nach.\n[ACTION:SUCHE] Köln & Dom"), (200, "157 Meter hoch. [ACTION:OEFFNEN] boese.exe")], "Erzähl was vom Dom", cards)
    assert texts == ["Ich schlage nach.", "157 Meter hoch."] and opened == []
    assert "Köln & Dom" in seen[1]["messages"][-1]["content"] and cards[0]["buttons"][0]["label"] == "dom.de"


def test_model_cannot_trigger_unlisted_actions(monkeypatch):
    called = []
    monkeypatch.setattr(pc, "power", called.append)
    talk(monkeypatch, [(200, "Bis dann. [ACTION:AUSSCHALTEN] jetzt")], "Erzähl was")
    assert called == []


def test_confirmation(monkeypatch):
    called = []
    monkeypatch.setattr(pc, "power", called.append)
    connection, _ = connect(monkeypatch, [])
    with connection as ws:
        for answer, expected in (("nein", []), ("ja bitte", ["aus"])):
            ws.send_json({"text": "Fahr den PC runter"}); assert "wirklich" in spoken(ws)[0]
            ws.send_json({"text": answer}); spoken(ws)
            assert called == expected


def test_screen(monkeypatch):
    monkeypatch.setattr(screen_capture, "capture_screen", lambda: b"jpg")
    texts, seen = talk(monkeypatch, [(200, "Ein Editor.")], "Was siehst du auf meinem Bildschirm?")
    assert texts == ["Ein Editor."] and seen[0]["messages"][0]["images"] == ["anBn"]


def test_open_order(monkeypatch, tmp_path):
    started, opened = [], []
    monkeypatch.setattr(pc, "start", started.append)
    monkeypatch.setattr(pc, "open_app", lambda n: "Rechner" if n == "Rechner" else None)
    monkeypatch.setattr(netz.webbrowser, "open", opened.append)
    (tmp_path / "Dokumente" / "Mietvertrag 2025.pdf").write_text("x")
    assert talk(monkeypatch, [], "öffne den Rechner")[0] == ["Rechner startet."]
    talk(monkeypatch, [], "öffne meine Downloads"); talk(monkeypatch, [], "öffne den Mietvertrag")
    assert [os.path.basename(s) for s in started] == ["Downloads", "Mietvertrag 2025.pdf"] and opened == []
    talk(monkeypatch, [], "öffne youtube"); talk(monkeypatch, [], "öffne heise.de")
    assert opened == ["https://youtube.com", "https://heise.de"]
    assert "finde ich hier nicht" in talk(monkeypatch, [], "öffne Quatschprogramm")[0][0] and len(opened) == 2


def test_open_only_websites(monkeypatch):
    monkeypatch.setattr(netz.webbrowser, "open", lambda u: pytest.fail(u))
    assert not netz.open_url("file:///C:/Windows/System32/calc.exe") and not netz.open_url("ms-settings://x")


def test_find_app():
    apps = [{"Name": n, "AppID": n} for n in ("Rechner", "Word", "WordPad", "Google Chrome", "Uninstall Spotify", "Spotify", "Visual Studio Code")]
    for said, name in {"Taschenrechner": "Rechner", "word": "Word", "Chrome": "Google Chrome", "spotify": "Spotify", "spotifi": "Spotify", "VS Code": "Visual Studio Code"}.items():
        assert pc.find_app(said, apps)["Name"] == name
    assert pc.find_app("Photoshop", apps) is None


def test_tidy_and_undo(tmp_path):
    root = tmp_path / "Desktop"
    for name in ("a.jpg", "b.pdf", "Spiel.lnk"):
        (root / name).write_text(name)
    (root / "Sortiert" / "Bilder").mkdir(parents=True); (root / "Sortiert" / "Bilder" / "a.jpg").write_text("alt")
    moves = pc.tidy("Desktop")
    assert len(moves) == 2 and (root / "Sortiert/Bilder/a.jpg").read_text() == "alt" and (root / "Sortiert/Bilder/a 2.jpg").read_text() == "a.jpg"
    assert (root / "Spiel.lnk").exists() and pc.undo(moves) == 2 and (root / "a.jpg").exists()


def test_memory_and_mail(monkeypatch):
    cards = []
    talk(monkeypatch, [], "Merk dir, dass Omas Mail oma@example.org ist")
    talk(monkeypatch, [], "Merk dir, dass Oma oma@example.org hat")
    assert "oma@example.org" in server.get_system_prompt()
    texts, seen = talk(monkeypatch, [(200, '{"betreff": "Sonntag", "text": "Hallo Oma,\\n\\nbis Sonntag & liebe Grüße"}')], "Schreib eine Mail an Oma, dass ich Sonntag komme", cards)
    assert cards[0]["lines"] == ["An: oma@example.org"] and seen[0]["format"]["required"] == ["betreff", "text"]
    program, gmail = dokumente.mail_links("a@b.de", "Hi & so", "x\ny")
    assert program == "mailto:a@b.de?subject=Hi%20%26%20so&body=x%0D%0Ay" and "su=Hi%20%26%20so" in gmail
    assert gedaechtnis.forget("alles") == 2


DECK = {"titel": "Sonne / Strom", "untertitel": "u", "folien": [{"titel": f"Folie {i}", "punkte": ["a", "b"], "notiz": "n"} for i in range(3)]}


def wait_for_card(ws, title):
    while True:
        msg = ws.receive_json()
        if msg["type"] == "card" and title in msg["card"]["title"]:
            return msg["card"]


def test_presentation_and_document(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(pc, "start", started.append)
    connection, _ = connect(monkeypatch, [(200, json.dumps(DECK)), (200, '{"titel": "Brief", "abschnitte": [{"ueberschrift": "", "absaetze": ["Hallo"]}]}')])
    with connection as ws:
        ws.send_json({"text": "Erstelle eine Präsentation über Sonne mit 3 Folien"})
        card = wait_for_card(ws, "Sonne  Strom.pptx")
        ws.send_json({"button": card["buttons"][0]["id"]})
        ws.send_json({"text": "Schreib einen Brief an die Stadt"})
        wait_for_card(ws, "Brief.docx")
    from pptx import Presentation
    path = tmp_path / "Dokumente" / "Jarvis" / "Sonne  Strom.pptx"
    assert started == [str(path)] and len(Presentation(path).slides) == 4
    assert "Hallo" in dokumente.read_file(str(tmp_path / "Dokumente/Jarvis/Brief.docx")) and "Folie 1" in dokumente.read_file(str(path))


def test_timer_rings(monkeypatch):
    monkeypatch.setattr(befehle, "parse_time", lambda t: (0.05, "Pizza"))
    connection, _ = connect(monkeypatch, [])
    with connection as ws:
        ws.send_json({"text": "Erinnere mich in 1 Minute an die Pizza"})
        while (msg := ws.receive_json()).get("text") != "Kleine Erinnerung: Pizza.":
            pass
        assert msg["turn"] == 0


def test_new_question_cancels_old_answer(monkeypatch):
    connection, _ = connect(monkeypatch, [])
    async def slow(*a, **k):
        await asyncio.sleep(30)
        yield "nie"
    server.jarvis.ai.stream = slow
    with connection as ws:
        ws.send_json({"text": "Erzähl mir alles", "turn": 1})
        ws.send_json({"text": "Wie viel ist 2 plus 2", "turn": 2})
        messages = []
        while not (messages and messages[-1]["type"] == "done" and messages[-1]["turn"] == 2):
            messages.append(ws.receive_json())
    assert [m["text"] for m in messages if m["type"] == "response"] == ["Das macht 4."]


def run_with_python(monkeypatch):
    """Das Ersatz-Claude ist ein Python-Skript: Windows startet es nur ueber Python."""
    real = asyncio.create_subprocess_exec
    monkeypatch.setattr(asyncio, "create_subprocess_exec", lambda program, *a, **k: real(sys.executable, program, *a, **k))


def test_claude_cli(monkeypatch, tmp_path):
    fake = tmp_path / "claude"
    fake.write_text("import json, os, sys\nq = sys.stdin.buffer.read().decode().split(chr(10))[0]\nprint(json.dumps({'result': f\"Du fragtest: {q} Schluessel:{os.environ.get('ANTHROPIC_API_KEY', '')}.\"}))\n")
    run_with_python(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setattr(befehle.Claude, "program", staticmethod(lambda: str(fake)))
    texts, seen = talk(monkeypatch, [], "Frag Claude, wie ich eine Firma gründe")
    assert texts == ["Du fragtest: wie ich eine Firma gründe Schluessel:."] and seen == []


def test_ai_in_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(befehle.Claude, "program", staticmethod(lambda: None))
    monkeypatch.setattr(netz.webbrowser, "open", opened.append)
    talk(monkeypatch, [], "Frag Claude, was 1 & 1 ist"); talk(monkeypatch, [], "Frag ChatGPT nach einem Logo")
    assert opened == ["https://claude.ai/new?q=was%201%20%26%201%20ist", "https://chatgpt.com/?q=nach%20einem%20Logo"]


def test_web_parsing():
    rss = b"<rss><channel><item><title>T</title><link>https://x</link><description>D</description></item></channel></rss>"
    assert netz.parse_news(rss) == [{"title": "T", "url": "https://x", "text": "D"}]
    page = f"<html><body><nav><p>{'Menü ' * 30}</p></nav><article><p>{'Wichtiger Satz. ' * 20}</p><script>x</script></article></body></html>".encode()
    assert netz.page_text(page).startswith("Wichtiger Satz") and "Men" not in netz.page_text(page)


@pytest.mark.parametrize("headers", [{}, {"origin": "https://evil.example"}])
def test_foreign_pages_rejected(headers):
    with pytest.raises(WebSocketDisconnect):
        with TestClient(server.app).websocket_connect("/ws", headers=headers):
            pass


def test_edge_voice_and_fallback(monkeypatch):
    class Good:
        def __init__(self, *a, **k): pass
        async def stream(self):
            yield {"type": "audio", "data": b"ab"}
            yield {"type": "SentenceBoundary"}
            yield {"type": "audio", "data": b"c"}
    monkeypatch.setattr(tts.edge_tts, "Communicate", Good)
    assert asyncio.run(tts.synthesize("Hallo", {})) == b"abc"
    def boom(*a, **k): raise RuntimeError("403")
    monkeypatch.setattr(tts.edge_tts, "Communicate", boom)
    assert asyncio.run(tts.synthesize("Hallo", {})) == b""


def test_speaks_sentence_by_sentence(monkeypatch):
    texts, _ = talk(monkeypatch, [(200, "Nun ja, es ist der 3. Januar und kalt. Zieh dich warm an.")], "Erzähl was")
    assert texts == ["Nun ja, es ist der 3. Januar und kalt.", "Zieh dich warm an."]


def test_voice_is_saved(monkeypatch):
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        assert ws.receive_json()["voice"] == "browser"
        ws.send_json({"voice": "gibtsnicht"}); assert spoken(ws) == []
        ws.send_json({"voice": "browser"}); assert len(spoken(ws)) == 1
    with open(cfg, encoding="utf-8") as f:
        assert json.load(f)["city"] == "Köln"
    c = {"tts_provider": "browser"}
    assert tts.choose_voice(c, "de-DE-KatjaNeural") and tts.current_voice(c) == "de-DE-KatjaNeural"


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_update_keeps_config(tmp_path):
    (tmp_path / "config.json").write_text("mein")
    n = aktualisieren.unpack(make_zip({"x-main/server.py": "neu", "x-main/a/b.js": "b", "x-main/config.json": "weg"}), str(tmp_path))
    assert n == 2 and (tmp_path / "server.py").read_text() == "neu" and (tmp_path / "config.json").read_text() == "mein"
    with pytest.raises(ValueError):
        aktualisieren.unpack(make_zip({"x/../../boese.txt": "x"}), str(tmp_path))
