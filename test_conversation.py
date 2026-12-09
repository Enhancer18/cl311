"""Deterministic Part A checks; model behavior is tested separately with real Ollama."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from llm.conversation import handle_turn, new_session


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.patches = [
            patch("llm.conversation.translate_inbound", side_effect=lambda text: {
                "language": "English", "english": text}),
            patch("llm.conversation.redact", side_effect=lambda text: {"redacted_text": text}),
            patch("llm.conversation.is_private_request", return_value=False),
            patch("llm.conversation.extract_details", side_effect=self.details),
            patch("llm.conversation.ollama.chat", return_value={
                "message": {"content": "Please continue with the requested details."}}),
        ]
        self.mocks = [item.start() for item in self.patches]
        patch("llm.conversation.translate_reply", side_effect=lambda text, language: {
            "translated_reply": text}).start()
        self.addCleanup(patch.stopall)

    @staticmethod
    def details(text):
        return {
            "location": "Pine Street" if "Pine Street" in text else None,
            "when": "three days" if "three days" in text else None,
            "crew_needs": "repair streetlight",
        }

    def test_complete_flow_and_accumulated_report(self):
        session = new_session()
        self.assertEqual(handle_turn(session, "A streetlight is broken.")["stage"], "location")
        self.assertEqual(handle_turn(session, "Near Pine Street.")["stage"], "contact")
        self.assertIn("A streetlight is broken.", session["draft"]["text"])
        self.assertEqual(handle_turn(session, "skip")["stage"], "additional")
        result = handle_turn(session, "It has been broken for three days.")
        self.assertTrue(result["ready"])
        self.assertEqual(result["draft"]["when"], "three days")
        self.assertIn("Pine Street", result["draft"]["text"])

    def test_vague_location_and_skip_do_not_advance(self):
        session = new_session()
        handle_turn(session, "A streetlight is broken.")
        self.assertEqual(handle_turn(session, "over there")["stage"], "location")
        self.assertEqual(handle_turn(session, "skip")["stage"], "location")

    def test_private_contact_never_goes_to_chat_or_report(self):
        session = new_session()
        handle_turn(session, "Broken light on Pine Street.")
        handle_turn(session, "253-555-0142 or citizen@example.com")
        self.assertEqual(session["draft"]["contact"]["email"], "citizen@example.com")
        self.assertNotIn("253-555", str(session["messages"]))
        self.assertNotIn("citizen@example.com", str(self.mocks[-1].call_args))
        self.assertNotIn("253-555", session["draft"]["text"])
        self.assertTrue(handle_turn(session, "no")["ready"])

    def test_invalid_contact_can_be_skipped(self):
        session = new_session()
        handle_turn(session, "Broken light on Pine Street.")
        self.assertEqual(handle_turn(session, "maybe")["stage"], "contact")
        self.assertEqual(handle_turn(session, "跳过")["stage"], "additional")

    def test_model_failure_preserves_previous_draft_and_history(self):
        session = new_session()
        handle_turn(session, "Broken light.")
        previous = deepcopy(session)
        self.mocks[-1].side_effect = ConnectionError("offline")
        result = handle_turn(session, "Pine Street")
        self.assertEqual(result["error"], "ConnectionError")
        self.assertEqual(session, previous)

    def test_sessions_and_returned_drafts_are_independent(self):
        first, second = new_session(), new_session()
        result = handle_turn(first, "Broken light on Pine Street.")
        result["draft"]["location"] = "changed outside"
        self.assertEqual(first["draft"]["location"], "Pine Street")
        self.assertEqual(second, new_session())

    def test_privacy_request_does_not_become_report_content(self):
        session = new_session()
        self.mocks[2].return_value = True
        result = handle_turn(session, "Who reported my house?")
        self.assertEqual(result["stage"], "issue")
        self.assertEqual(result["draft"]["text"], "")
        self.assertIn("refuse", self.mocks[-1].call_args.kwargs["messages"][0]["content"])

    def test_ready_handoff_and_empty_input_do_not_change_state(self):
        session = new_session()
        self.assertEqual(handle_turn(session, " ")["error"], "empty_message")
        handle_turn(session, "Broken light on Pine Street.")
        handle_turn(session, "skip")
        handle_turn(session, "no")
        before = deepcopy(session)
        self.assertTrue(handle_turn(session, "confirm")["ready"])
        self.assertEqual(session, before)

    def test_contact_acknowledgment_must_ask_additional_question(self):
        session = new_session()
        handle_turn(session, "Broken light on Pine Street.")
        self.mocks[-1].return_value = {"message": {
            "content": "Your information will be kept confidential."}}
        result = handle_turn(session, "253-555-0142")
        self.assertEqual(result["stage"], "additional")
        self.assertIn("anything else", result["reply"])
        self.assertNotIn("confidential", result["reply"])

    def test_draft_ready_never_claims_report_received(self):
        session = new_session()
        handle_turn(session, "Broken light on Pine Street.")
        handle_turn(session, "skip")
        self.mocks[-1].return_value = {"message": {"content": "Your report has been received."}}
        result = handle_turn(session, "skip")
        self.assertTrue(result["ready"])
        self.assertEqual(result["reply"], "Your draft is ready for review. It has not been submitted yet.")
        self.assertEqual(session["messages"][-1]["content"], result["reply"])

    def test_contact_question_includes_skip_option(self):
        session = new_session()
        self.mocks[-1].return_value = {"message": {
            "content": "Would you like to provide a phone number or email for staff?"}}
        result = handle_turn(session, "Broken light on Pine Street.")
        self.assertIn("skip", result["reply"])


if __name__ == "__main__":
    unittest.main()
