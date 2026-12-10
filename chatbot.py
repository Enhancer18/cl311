"""Phase 3 chatbot flow, shared by the website (app.py) and the terminal (python main.py phase3).

One resident's report goes like this:
    1. The first message goes through the Phase 2 routing (main.analyze_report). An unusual message or a
       private-data request gets its polite fixed reply at once and is saved with team null. An emergency
       adds "For an emergency, call 911."
    2. A city problem is collected over several turns by Part A (new_session / handle_turn, ollama.chat()),
       which asks for a missing location, optional contact details and anything else.
    3. When the draft is ready the resident reviews it: confirm() saves it with Part B (main.submit_report),
       edit_draft() corrects it, cancel() discards it.

Functions:
    new_state(sender) -> dict                 one resident's report in progress (sender = phone number)
    chat(state, text) -> dict                 {"messages": [{"text", "kind"}], "ready": bool, "draft": dict or None}
                                              kind is "bot", "emergency" or "info"
    public_draft(draft) -> dict or None       what may be shown on screen: never the contact details
    edit_draft(state, text=None, location=None, when=None) -> dict    the updated public draft
    confirm(state) -> (reply, ticket_id)      saves the draft; the state starts a new report afterwards
    cancel(state)                             discards the draft; nothing is saved
    my_tickets(sender) -> list                the resident's own city tickets, public fields only
Private contact details (draft["contact"]) are saved on the ticket's report for staff only.
"""
import llm.sorter as sorter
import main as engine
from llm.conversation import handle_turn, new_session
from llm.status import find_ticket, load_tickets, now_text, public_ticket
from llm.utils import save_data

UNUSUAL_HINT = ("To report a problem, say what is wrong and where, for example: "
                "\"The street light on Pine St is out.\"")


def new_state(sender):
    return {"sender": sender, "conv": new_session(), "raw_turns": [], "analysis": None, "draft": None}


def _restart(state):
    state.update(new_state(state["sender"]))


def public_draft(draft):
    if draft is None:
        return None
    return {"text": draft.get("text"), "location": draft.get("location"), "when": draft.get("when"),
            "crew_needs": draft.get("crew_needs"), "has_contact": bool(draft.get("contact"))}


def chat(state, text):
    """One resident message. Returns what to show and whether the draft is ready for review."""
    text = (text or "").strip()
    if not text:
        return {"messages": [{"text": "Please type a message.", "kind": "info"}], "ready": False, "draft": None}
    if state["draft"] is not None:
        return {"messages": [{"text": "Your report is ready. Please confirm, edit or cancel it.", "kind": "info"}],
                "ready": True, "draft": public_draft(state["draft"])}
    out = []
    conv = state["conv"]

    # Phase 2 routing on the first message of a report.
    if conv["stage"] == "issue" and state["analysis"] is None:
        message = {"time": now_text(), "sender": state["sender"], "location": None, "message": text}
        analysis = engine.analyze_report(message)
        if analysis["kind"] != "report":
            reply = engine.submit_report(message, analysis)
            _restart(state)
            out.append({"text": reply, "kind": "bot"})
            if analysis["kind"] == "unusual":
                out.append({"text": UNUSUAL_HINT, "kind": "info"})
            return {"messages": out, "ready": False, "draft": None}
        state["analysis"] = analysis
        if (analysis.get("sorted_report") or {}).get("urgency") == "emergency":
            out.append({"text": engine.EMERGENCY_LINE, "kind": "emergency"})

    if conv["stage"] != "contact":
        state["raw_turns"].append(text)   # contact details stay out of the saved message
    result = handle_turn(conv, text)
    out.append({"text": result["reply"], "kind": "bot"})
    if result["error"]:
        out.append({"text": "Something went wrong. Check that Ollama is running, then try again.", "kind": "info"})
    if result["ready"]:
        state["draft"] = result["draft"]
    return {"messages": out, "ready": state["draft"] is not None, "draft": public_draft(state["draft"])}


def edit_draft(state, text=None, location=None, when=None):
    draft = state["draft"]
    if text is not None and text.strip():
        draft["text"] = text.strip()
    if location is not None:
        draft["location"] = location.strip() or None
    if when is not None:
        draft["when"] = when.strip() or None
    return public_draft(draft)


def confirm(state):
    """Part B saves the confirmed draft. Returns the reply sent and the ticket id."""
    draft = state["draft"]
    if draft is None:
        raise ValueError("There is no draft to send.")
    if not draft.get("location"):
        raise ValueError("Please add where the problem is before sending.")
    analysis = state["analysis"] or {}
    time = now_text()
    sender = state["sender"]
    message = {"time": time, "sender": sender, "location": None,
               "message": "\n".join(state["raw_turns"]) or draft["text"]}
    try:
        sorted_report = sorter.sort_report(draft["text"])
    except Exception:
        sorted_report = analysis.get("sorted_report") or {"team": "customer_service", "urgency": "normal"}
    confirmed = {
        "kind": "report",
        "language": state["conv"].get("language") or analysis.get("language") or "English",
        "text": draft["text"],
        "sorted_report": sorted_report,
        "details": {"location": draft.get("location"), "when": draft.get("when"),
                    "crew_needs": draft.get("crew_needs")},
    }
    reply = engine.submit_report(message, confirmed)

    # Find the saved report and attach the private contact (staff only).
    tickets = load_tickets()
    ticket_id = None
    for ticket in tickets:
        for report in ticket.get("reports", []):
            if report.get("sender") == sender and report.get("time") == time:
                ticket_id = ticket["id"]
                if draft.get("contact"):
                    report["contact"] = draft["contact"]
    if draft.get("contact"):
        save_data("tickets.json", tickets)
    _restart(state)
    return reply, ticket_id


def cancel(state):
    _restart(state)


def my_tickets(sender):
    tickets = load_tickets()
    mine = []
    for item in engine.list_tickets_for_sender(sender):
        ticket = find_ticket(tickets, item["id"])
        if ticket and ticket.get("team"):   # not unusual messages or private-data requests
            mine.append(public_ticket(ticket))
    return mine
