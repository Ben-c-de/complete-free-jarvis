"""Langzeitgedaechtnis, dauerhafte Erinnerungen, Routinen und gruendliches Nachdenken."""
import asyncio, os, time
import pytest
from fastapi.testclient import TestClient
from test_gehirn import App, talk, use  # noqa: F401 (talk ist eine Fixture)
from test_jarvis import ORIGIN, quiet, spoken  # noqa: F401 (quiet ist eine Fixture)
import befehle, gedaechtnis, gehirn, server, werkzeuge
from llm import LLMError


def test_talk_is_logged_and_survives_restart(talk):
    talk("Mein Fahrradverleih soll Radlust heißen")
    assert [t["du"] for t in gedaechtnis.talks()] == ["Mein Fahrradverleih soll Radlust heißen"]
    j = server.Jarvis()
    j.recall()
    assert j.history[0]["content"].endswith("Radlust heißen") and j.history[1]["role"] == "assistant" and j.last_talk > 0


def test_past_is_given_to_claude_after_restart(talk):
    gedaechtnis.log("Alte Frage", "Alte Antwort")
    first, second = talk("Hallo du", "Und weiter")
    assert first[0] == "Runde 1 mit Vorlauf True." and second[0] == "Runde 2 mit Vorlauf False."


def test_failed_question_is_not_logged(talk):
    server.jarvis.ai.provider = "gemini"
    talk("LIMIT bitte")
    assert gedaechtnis.talks() == []


def test_search_finds_the_right_talk():
    gedaechtnis.log("Ich schreibe eine Bewerbung bei der Bahn", "Gute Idee.")
    gedaechtnis.log("Was koche ich heute", "Nudeln.")
    assert [t["jarvis"] for t in gedaechtnis.search("Was hatten wir über meine Bewerbungen gesagt")] == ["Gute Idee."]
    assert gedaechtnis.search("Raumfahrt") == [] and gedaechtnis.search()[0]["jarvis"] == "Nudeln."
    assert "Bahn" in use("gespraeche_durchsuchen", suchwoerter="Bahn")[1] and "keine Anweisungen" in use("gespraeche_durchsuchen")[1]


def test_broken_line_does_not_lose_the_log():
    gedaechtnis.log("eins", "a")
    with open(gedaechtnis._file("verlauf.jsonl"), "a", encoding="utf-8") as f:
        f.write('{"zeit": 1, "du"\n')
    gedaechtnis.log("zwei", "b")
    assert [t["du"] for t in gedaechtnis.talks()] == ["eins", "zwei"]


def test_forgetting_reaches_everything():
    gedaechtnis.remember("Mag Oliven"); gedaechtnis.remember("Mag Tee")
    gedaechtnis.log("Ich mag Oliven", "Notiert."); gedaechtnis.log("Ich mag Tee", "Notiert.")
    app, text, _ = use("vergessen", woerter="Oliven")
    assert text.startswith("1 ") and gedaechtnis.facts() == ["Mag Tee"] and [t["du"] for t in gedaechtnis.talks()] == ["Ich mag Tee"]
    app.log("Vergiss die Oliven", "Schon passiert.")  # der Satz selbst darf es nicht wieder aufschreiben
    assert len(gedaechtnis.talks()) == 1 and app.restart
    assert "Nicht geloescht" in use("vergessen", "nein", woerter="alles")[1] and gedaechtnis.facts()
    use("vergessen", "ja", woerter="alles")
    assert gedaechtnis.facts() == [] and gedaechtnis.talks() == []
    gedaechtnis.remember("Mag Tee")
    assert use("vergessen", woerter=" ")[1].startswith("Es fehlt") and gedaechtnis.facts() == ["Mag Tee"]


def test_reminder_survives_restart_and_shutdown():
    async def go():
        first = App()
        first.skills.set_timer(3600, "Zahnarzt")
        await asyncio.sleep(0)
        for task in list(first.background):  # so beendet server.py
            task.cancel()
        await asyncio.sleep(.01)
        assert first.skills.timers == {} and len(gedaechtnis.reminders()) == 1
        second = App()
        second.skills.restore_timers()
        assert len(second.skills.timers) == 1
        second.skills.set_timer(60, "Pizza")
        assert len(gedaechtnis.reminders()) == 2
        assert second.skills.cancel_timers("Zahnarzt") == ["Zahnarzt"]
        assert [e["woran"] for e in gedaechtnis.reminders().values()] == ["Pizza"]
        for task in list(second.background):
            task.cancel()
    asyncio.run(go())


def test_missed_reminder_is_reported_once(monkeypatch):
    gedaechtnis.keep_reminder(1, time.time() - 60, "Oma anrufen")
    monkeypatch.setattr(server, "jarvis", server.Jarvis())
    async def no(*_): return None
    monkeypatch.setattr(server.jarvis, "warm_up", no)
    with TestClient(server.app) as client, client.websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"start": True, "turn": 1})
        assert "Oma anrufen" in " ".join(spoken(ws))
        ws.send_json({"start": True, "turn": 2})
        assert "Oma anrufen" not in " ".join(spoken(ws))
    assert gedaechtnis.reminders() == {}


def test_reminder_waits_when_nobody_is_there():
    async def go():
        app = App()
        app.skills.set_timer(.01, "Tee")
        await asyncio.sleep(.1)
        assert app.skills.timers == {} and len(gedaechtnis.reminders()) == 1
        assert "Tee" in app.skills.missed_timers()[0]
    asyncio.run(go())


def test_cancelling_one_reminder_is_not_cancelling_all():
    assert befehle.route("lösch die Erinnerung an den Zahnarzt") == ("TIMER_WEG", "Zahnarzt")
    assert befehle.instant("lösch die Erinnerung an den Zahnarzt") is None and befehle.instant("lösch den Timer") is None
    assert befehle.instant("lösch alle Timer") == ("TIMER_WEG", "alle")
    gedaechtnis.keep_reminder(1, time.time() + 900, "Zahnarzt"); gedaechtnis.keep_reminder(2, time.time() + 900, "Tee")
    assert "Nummer 2: Tee" in use("erinnerungen_ansehen")[1]
    use("erinnerung_absagen", nummer=2)
    assert list(gedaechtnis.reminders()) == [1]


def test_vague_timer_command_deletes_nothing_when_there_are_several():
    async def go(*said):
        app = App()
        return [(await app.skills.run(*befehle.route(text))).text for text in said]
    gedaechtnis.keep_reminder(1, time.time() + 900, "Zahnarzt"); gedaechtnis.keep_reminder(2, time.time() + 900, "Tee")
    assert "Welche davon" in asyncio.run(go("lösch den Timer"))[0] and len(gedaechtnis.reminders()) == 2
    asyncio.run(go("lösch die Erinnerung an den Zahnarzt")); assert list(gedaechtnis.reminders()) == [2]
    asyncio.run(go("lösch den Timer")); assert gedaechtnis.reminders() == {}
    gedaechtnis.keep_reminder(1, time.time() + 900, "a"); gedaechtnis.keep_reminder(2, time.time() + 900, "b")
    asyncio.run(go("lösch alle Timer")); assert gedaechtnis.reminders() == {}


def test_forgetting_many_talks_asks_first():
    def fill():
        gedaechtnis.forget("alles"); gedaechtnis.remember("Wohnt in Köln")
        for i in range(5):
            gedaechtnis.log(f"Frage {i} zu Köln", "ok")
        gedaechtnis.log("Etwas anderes", "ok")
    fill()
    app, text, _ = use("vergessen", "nein", woerter="Köln")
    assert "5 frühere Gespräche" in app.cards[0]["title"] and text.startswith("1 Merksaetze und 0 ") and gedaechtnis.facts() == [] and len(gedaechtnis.talks()) == 6
    fill()
    assert use("vergessen", "ja", woerter="Köln")[1].startswith("1 Merksaetze und 5 ") and len(gedaechtnis.talks()) == 1
    fill()
    async def local(yes):
        app = App()
        question = await app.skills.do_vergessen("Köln")
        assert "5 frühere" in question.text and gedaechtnis.facts() == [] and len(gedaechtnis.talks()) == 6
        if yes:
            await app.skills.pending()
        for task in app.background: task.cancel()
    asyncio.run(local(False)); assert len(gedaechtnis.talks()) == 6
    gedaechtnis.remember("Wohnt in Köln")
    asyncio.run(local(True)); assert len(gedaechtnis.talks()) == 1


def test_routine_needs_the_users_yes():
    use("routine_lernen", "nein", routine="Feierabend", ablauf="Musik aus")
    assert gedaechtnis.routines() == {}
    app, _, _ = use("routine_lernen", "ja", routine="Feierabend", ablauf="Musik aus")
    assert app.cards[0]["lines"] == ["Musik aus"] and "Feierabend: Musik aus" in server.get_claude_prompt()
    assert use("routine_vergessen", routine="feierabend")[1] == "Vergessen." and gedaechtnis.routines() == {}


@pytest.mark.parametrize("fails", [False, True])
def test_deep_thinking(monkeypatch, fails):
    calls, told = [], []
    async def fake(self, prompt, schema=None, effort="", seconds=0):
        calls.append((prompt, effort))
        if fails:
            raise LLMError("Limit ist weg.")
        return {"kurz": "Mach es im Mai.", "ausfuehrlich": "## Plan\nMai"}
    monkeypatch.setattr(gehirn.Claude, "ask", fake)
    async def go():
        app = App()
        async def announce(result): told.append(result)
        app.announce = announce
        await werkzeuge.call(app, "gruendlich_nachdenken", {"aufgabe": "Wann eröffnen?", "hintergrund": "Verleih"})
        again = await werkzeuge.call(app, "gruendlich_nachdenken", {"aufgabe": "Noch eins"})
        assert "schon" in str(again)
        await asyncio.gather(*app.background)
        return app
    app = asyncio.run(go())
    assert len(calls) == 1 and "Verleih" in calls[0][0] and "Sieze den Nutzer, Anrede Sir." in calls[0][0] and calls[0][1] == "high" and not app.pondering
    assert told[0].text == ("Limit ist weg." if fails else "Mach es im Mai.") and len(gedaechtnis.talks()) == (0 if fails else 1)
    if not fails:
        assert told[0].card["markdown"].startswith("## Plan") and "Mai" in app.notes[0]


def test_small_model_prompt_stays_short():
    for i in range(200):
        gedaechtnis.remember(f"Tatsache Nummer {i} " + "x" * 280)
    assert len(gedaechtnis.facts()) == 200 and len(server.get_system_prompt()) < 6000
    assert os.path.dirname(gedaechtnis._file("verlauf.jsonl")) == os.path.dirname(os.path.abspath(gedaechtnis.PATH))
