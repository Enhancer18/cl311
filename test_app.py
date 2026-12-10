"""Checks of the CityLink 311 website (app.py) and of python main.py phase2 / phase3,
with stand-in models, so no Ollama is needed.

Run from the project folder:
    python -m unittest test_app -v

The real data/tickets.json is saved before each test and put back afterwards.
These tests check the website's flows (resident chat, confirmation, staff login, status updates,
privacy). They use fixed fake model answers, so they do not measure the real model's reliability:
for that, run the site with Ollama, or use Staff > Test tools with data/test_messages.json.
"""
import json
import os
import re
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TICKETS = os.path.join(HERE, "data", "tickets.json")

# A stand-in for the ollama package: answers in the formats our tools expect.
fake = types.ModuleType("ollama")


class _Answer(dict):
    def __init__(self, text):
        super().__init__(response=text)
        self.response = text


def _generate(model, prompt, format=None, options=None, **kwargs):
    query = prompt.split("<query>")[-1]
    if "city_problem" in prompt:
        return _Answer('{"city_problem": %s}' % ("false" if "weather" in query.lower() else "true"))
    if '"line"' in prompt and "Lines:" in query:
        lines = re.findall(r"^(\d+)\. (.*)$", query, re.M)
        report = query.split("Report:")[-1].lower()
        for number, line in lines:
            if "light" in report and "street light" in line.lower():
                return _Answer('{"line": %s}' % number)
        return _Answer('{"line": 1}')
    if "Tickets:" in query and "New report:" in query:
        return _Answer('{"ticket": 0}')
    return _Answer('{"source": "none"}')


def _chat(model, messages, options=None, **kwargs):
    # Part A's next question is in the system message; echoing it is a valid reply.
    return {"message": {"content": messages[0]["content"].split("Next-step instruction: ")[-1]}}


fake.generate, fake.chat = _generate, _chat
sys.modules["ollama"] = fake
sys.path.insert(0, HERE)

import main                                    # noqa: E402
import llm.conversation as conversation        # noqa: E402
import llm.sorter as sorter                    # noqa: E402
from llm.utils import load_data, save_data     # noqa: E402
from streamlit.testing.v1 import AppTest       # noqa: E402


def _english(text):
    return {"language": "English", "english": text, "back_translation": None}


def _details(text):
    return {"location": "Pine St and 3rd Ave" if "Pine" in text else None,
            "when": "three days" if "three days" in text else None,
            "crew_needs": "Fix the street light"}


for module in (main, conversation):
    module.translate_inbound = _english
    module.redact = lambda text: {"redacted_text": text, "items_hidden": 0}
    module.is_private_request = lambda text: "phone number of the person" in text
    module.translate_reply = lambda reply, language: {"translated_reply": reply}
    module.extract_details = _details
main.sort_report = sorter.sort_report = lambda text: {"team": "public_works", "urgency": "high"}

# If another test file loaded our modules with the real ollama first, point them at the stand-in too.
for _name, _module in list(sys.modules.items()):
    if (_name.startswith("llm") or _name in ("main", "chatbot")) and hasattr(_module, "ollama"):
        _module.ollama = fake


class WebsiteTest(unittest.TestCase):
    def setUp(self):
        with open(TICKETS, encoding="utf-8") as file:
            self.saved = file.read()
        save_data("tickets.json", [])

    def tearDown(self):
        with open(TICKETS, "w", encoding="utf-8") as file:
            file.write(self.saved)

    def open_app(self):
        app = AppTest.from_file(os.path.join(HERE, "app.py"), default_timeout=60)
        app.run()
        self.assertFalse(app.exception)
        return app

    def click(self, app, label):
        next(b for b in app.button if b.label == label).click().run()
        self.assertFalse(app.exception)

    def resident(self, phone="253-555-0101"):
        app = self.open_app()
        self.click(app, "Report or track a problem")
        app.text_input[0].set_value(phone)
        self.click(app, "Continue")
        return app

    def say(self, app, text):
        app.chat_input[0].set_value(text).run()
        self.assertFalse(app.exception)

    def staff(self):
        app = self.open_app()
        self.click(app, "Staff sign in")
        app.text_input[0].set_value("staff")
        app.text_input[1].set_value("cl311demo")
        self.click(app, "Sign in")
        return app

    def report_streetlight(self, app):
        for text in ["There is a broken streetlight.", "Near Pine Street and 3rd Avenue.",
                     "my email is jo@example.com", "It has been broken for three days."]:
            self.say(app, text)

    def test_resident_needs_a_phone_number(self):
        app = self.open_app()
        self.click(app, "Report or track a problem")
        app.text_input[0].set_value("123")
        self.click(app, "Continue")
        self.assertTrue(any("10 digits" in error.value for error in app.error))
        self.assertEqual(len(app.chat_input), 0)

    def test_report_is_saved_after_confirm(self):
        app = self.resident()
        self.report_streetlight(app)
        self.assertEqual(load_data("tickets.json"), [], "nothing is saved before Confirm")
        card = " ".join(m.value for m in app.markdown if "cl-review" in m.value)
        self.assertIn("Pine St and 3rd Ave", card)
        self.assertNotIn("jo@example.com", card, "contact details are not shown on the card")
        next(b for b in app.button if "Confirm" in b.label).click().run()
        self.assertFalse(app.exception)
        ticket = load_data("tickets.json")[0]
        self.assertEqual((ticket["id"], ticket["team"], ticket["location"]),
                         ("T-0001", "public_works", "Pine St and 3rd Ave"))
        report = ticket["reports"][0]
        self.assertEqual(report["sender"], "2535550101")
        self.assertEqual(report["contact"]["email"], "jo@example.com")
        self.assertNotIn("jo@example.com", report["message"], "contact stays out of the saved message")
        self.assertIn("T-0001", report["reply"])

    def test_edit_and_cancel(self):
        app = self.resident()
        self.report_streetlight(app)
        next(b for b in app.button if "Edit" in b.label).click().run()
        next(t for t in app.text_input if t.label == "Where").set_value("Pine St and 5th Ave")
        next(b for b in app.button if b.label == "Save changes").click().run()
        self.assertTrue(any("Pine St and 5th Ave" in m.value for m in app.markdown if "cl-review" in m.value))
        next(b for b in app.button if "Cancel" in b.label).click().run()
        self.assertFalse(app.exception)
        self.assertEqual(load_data("tickets.json"), [], "a cancelled draft is not saved")

    def test_unusual_message_gets_fixed_reply(self):
        app = self.resident()
        self.say(app, "What's the weather this weekend?")
        replies = [message.markdown[0].value for message in app.chat_message]
        self.assertTrue(any("only help with requests for city services" in text for text in replies))
        self.assertIsNone(load_data("tickets.json")[0]["team"])

    def test_staff_login(self):
        app = self.open_app()
        self.click(app, "Staff sign in")
        app.text_input[0].set_value("staff")
        app.text_input[1].set_value("wrong")
        self.click(app, "Sign in")
        self.assertTrue(any("Wrong username or password" in error.value for error in app.error))
        self.assertEqual(len(app.tabs), 0, "staff pages stay hidden")

    def test_status_update_reaches_the_resident(self):
        app = self.resident()
        self.report_streetlight(app)
        next(b for b in app.button if "Confirm" in b.label).click().run()

        staff = self.staff()
        next(s for s in staff.selectbox if s.label == "New status").set_value("in_progress")
        staff.text_area[0].set_value("Crew scheduled for Thursday")
        next(b for b in staff.button if b.label == "Save update").click().run()
        self.assertFalse(staff.exception)
        ticket = load_data("tickets.json")[0]
        self.assertEqual((ticket["stage"], ticket["status"]), ("in_progress", "open"))
        self.assertEqual(ticket["status_history"][0]["note"], "Crew scheduled for Thursday")

        resident = self.resident()
        page = " ".join(m.value for m in resident.markdown)
        self.assertIn("Crew scheduled for Thursday", page)
        self.assertNotIn("jo@example.com", page, "residents never see contact details")

    def test_example_button_and_next_step_button(self):
        app = self.resident()
        self.click(app, "💡 Street light out")   # example message starts the chat
        self.assertTrue(any("street light on Pine St" in m.markdown[0].value for m in app.chat_message))
        for text in ["skip", "no"]:
            self.say(app, text)
        next(b for b in app.button if "Confirm" in b.label).click().run()
        staff = self.staff()
        self.click(staff, "Move to Assigned →")
        self.assertEqual(load_data("tickets.json")[0]["stage"], "assigned")

    def test_residents_only_see_their_own_reports(self):
        app = self.resident()
        self.report_streetlight(app)
        next(b for b in app.button if "Confirm" in b.label).click().run()
        other = self.resident("206-555-0199")
        self.assertTrue(any("no reports yet" in info.value for info in other.info))

    def test_staff_test_tools_run_a_messages_file(self):
        staff = self.staff()
        next(r for r in staff.radio if r.label == "Messages file").set_value("From the data folder").run()
        next(b for b in staff.button if b.label == "Run messages").click().run()
        self.assertFalse(staff.exception)
        with open(os.path.join(HERE, "data", "test_messages.json"), encoding="utf-8") as file:
            count = len(json.load(file))
        tickets = load_data("tickets.json")
        self.assertEqual(sum(t["report_count"] for t in tickets), count, "every message is saved")



class TerminalTest(unittest.TestCase):
    """python main.py phase2 <file> and python main.py phase3."""

    def setUp(self):
        with open(TICKETS, encoding="utf-8") as file:
            self.saved = file.read()
        save_data("tickets.json", [])

    def tearDown(self):
        with open(TICKETS, "w", encoding="utf-8") as file:
            file.write(self.saved)

    def run_main(self, args, typed):
        import builtins
        import contextlib
        import io
        answers = iter(typed)
        original_input, original_argv = builtins.input, sys.argv
        builtins.input = lambda prompt="": next(answers)
        sys.argv = ["main.py"] + args
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                main.main()
        finally:
            builtins.input, sys.argv = original_input, original_argv
        return output.getvalue()

    def test_phase2_file_runs_without_typing(self):
        self.run_main(["phase2", os.path.join(HERE, "data", "test_messages.json")], typed=[])
        with open(os.path.join(HERE, "data", "test_messages.json"), encoding="utf-8") as file:
            count = len(json.load(file))
        self.assertEqual(sum(t["report_count"] for t in load_data("tickets.json")), count)

    def test_phase3_chatbot_saves_only_after_confirm(self):
        out = self.run_main(["phase3"], typed=[
            "253-555-0101", "There is a broken streetlight.", "Near Pine Street and 3rd Avenue.",
            "skip", "no", "/quit"])
        self.assertIn("Please check your report", out)
        self.assertEqual(load_data("tickets.json"), [], "nothing is saved before confirm")
        out = self.run_main(["phase3"], typed=[
            "253-555-0101", "There is a broken streetlight.", "Near Pine Street and 3rd Avenue.",
            "skip", "no", "confirm", "/reports", "/quit"])
        self.assertIn("Your ticket number is T-0001", out)
        self.assertIn("T-0001 | Public Works | Open", out)


class VagueLocationTest(unittest.TestCase):
    """"in the alley" or "outside my house" is not a location the crew can find."""

    def test_is_vague_location(self):
        from llm.utils import is_vague_location
        for text in (None, "", "outside my house", "in the alley", "on my street", "over there"):
            self.assertTrue(is_vague_location(text), text)
        for text in ("Pearl St", "Near Pine Street and 3rd Avenue", "Wright Park playground", "S 56th St"):
            self.assertFalse(is_vague_location(text), text)

    def test_chat_asks_where_when_location_is_vague(self):
        original = conversation.extract_details
        conversation.extract_details = lambda text: {
            "location": "6th Ave and Prospect St" if "6th" in text else "in the alley",
            "when": None, "crew_needs": "Remove the mattresses"}
        try:
            session = conversation.new_session()
            first = conversation.handle_turn(session, "Someone dumped old mattresses in the alley.")
            self.assertEqual(first["stage"], "location", "a vague place makes it ask where")
            second = conversation.handle_turn(session, "Behind 6th Ave and Prospect St")
            self.assertEqual(second["stage"], "contact")
            self.assertIn("6th", second["draft"]["location"])
        finally:
            conversation.extract_details = original

    def test_phase2_vague_location_asks_for_street(self):
        original = main.extract_details
        main.extract_details = lambda text: {"location": "outside my house", "when": None, "crew_needs": None}
        try:
            analysis = main.analyze_report({"time": "2026-12-01 09:00", "sender": "2535550101",
                                            "location": None, "message": "The street light outside my house is out."})
            self.assertIsNone(analysis["details"]["location"])
        finally:
            main.extract_details = original


if __name__ == "__main__":
    unittest.main()
