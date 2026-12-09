"""Run Part A only: python conversation_demo.py. No tickets are saved."""
import json

from llm.conversation import handle_turn, new_session


def main():
    session = new_session()
    print("CityLink311 draft collector. Describe a city problem.")
    print("/reset starts a fresh draft; /quit exits. Nothing is submitted here.")
    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if text.lower() == "/quit":
            break
        if text.lower() == "/reset":
            session = new_session()
            print("New draft. Please describe the issue.")
            continue
        result = handle_turn(session, text)
        print("Assistant:", result["reply"])
        print("Stage:", result["stage"])
        if result["error"]:
            print("Diagnostic:", result["error"], "(check that Ollama is running)")
        if result["ready"]:
            public_draft = {key: value for key, value in result["draft"].items() if key != "contact"}
            print("\nDraft for Part B (NOT submitted):")
            print(json.dumps(public_draft, ensure_ascii=False, indent=2))
            print("Private contact supplied:", bool(result["draft"]["contact"]))
            print("Use /reset for another draft, or /quit.")


if __name__ == "__main__":
    main()
