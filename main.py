"""CityLink 311: joins the tools into one assistant.

Run from the project folder:
  Phase 2 assistant (main_phase2): one message in, one reply out
    python main.py phase2 data/test_messages.json   send every message in a JSON file (the README format)
    python main.py data/test_messages.json          the same
    python main.py phase2                           type messages yourself ("demo" sends data/cases.json)
  Phase 3 chatbot (main_phase3): asks for anything missing, you confirm before it is saved
    python main.py phase3                           (or just: python main.py)
  Website for residents and staff (uses the same Phase 3 chatbot)
    python -m streamlit run app.py

Each message is a dict: {"time", "sender", "location", "message"} (see the README).
Tickets are saved in data/tickets.json after every message. Start a test run with data/tickets.json = [].

What happens to one message (process_message):
    1. Language:  translate_inbound -> the message in English.
    2. Privacy:   redact -> names, phones and emails hidden. Only this redacted text goes to later tools.
    3. Route:     is_private_request -> "private_request", is_city_problem -> "report" or "unusual".
    4. A report:  sort_report, extract_details (backup: street names in the text), find_duplicate
                  (backup: open tickets sent from nearby phones) -> new ticket or add to the open ticket,
                  write_reply + check_reply (fact checked), "For an emergency, call 911." first if urgent.
       Unusual message or private-data request: a fixed, polite reply (no facts from the LLM), saved
       as a ticket with team null.
    5. Language:  translate_reply -> the reply in the resident's language.
    6. Save:      the message, its sender and the exact reply go in ticket["reports"].
Every message is saved, even if a tool fails: the failed step uses a safe default instead.
"""
import json
import math
import re
import sys
from datetime import datetime

import ollama

from llm.details import extract_details
from llm.duplicates import find_duplicate
from llm.fact_check import check_reply
from llm.language import has_chinese_prose, translate_inbound, translate_reply
from llm.privacy import redact, is_private_request
from llm.reply import fixed_reply, write_reply
from llm.sorter import match_policy_request, sort_report
from llm.utils import is_vague_location, load_data, save_data, read_json
from llm.contact import collect_contact

# Fixed replies. Their facts are copied word for word from data/policy.txt, so no LLM is needed.
EMERGENCY_LINE = "For an emergency, call 911."
PRIVATE_REPLY = ("Sorry, we can't share another resident's private information, "
                 "such as who made a report or their contact details.")
UNUSUAL_REPLY = ("Sorry, we can only help with requests for city services. "
                 "Tacoma FIRST 311 is the best way to ask for a city service and follow its progress. "
                 "You can report online 24 hours a day at tacoma.gov/311 or with the Tacoma FIRST 311 mobile app.")

# Last check before a reply is sent: no phone numbers or email addresses in it.
PHONE = re.compile(r"\(?\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


# ---------------------------------------------------------------------------
# Small helpers

def safe(step, function, *args, default=None):
    """Runs one tool. If it fails, prints why and returns the default, so the message is never lost."""
    try:
        return function(*args)
    except Exception as error:
        print(f"  [{step} failed: {error}. Using a safe default.]")
        return default


def basic_redact(text):
    """Used only if the Privacy tool fails: hides phone numbers and email addresses with code."""
    text = PHONE.sub("[PHONE]", text)
    return EMAIL.sub("[EMAIL]", text)


def has_contact_details(reply):
    return PHONE.search(reply) is not None or EMAIL.search(reply) is not None


# Street names such as "S 19th St", "Union Ave", "N Proctor St" (used only if Details finds no location).
STREET = re.compile(r"\b(?:(?:N|S|E|W|NE|NW|SE|SW)\.? )?(?:\d+(?:st|nd|rd|th)|[A-Z][a-z]+)"
                    r" (?:St|Street|Ave|Avenue|Way|Blvd|Boulevard|Rd|Road|Dr|Drive|Pl|Place)\b")


def street_names(text):
    """Backup for Details: the street names written in the English text, such as "S 19th St near Union Ave"."""
    names = []
    for found in STREET.finditer(text):
        if found.group(0) not in names:
            names.append(found.group(0))
    if not names:
        return None
    return " near ".join(names[:2])


def metres_apart(a, b):
    """Distance in metres between two phone locations {"latitude", "longitude"}."""
    lat1, lon1 = math.radians(a["latitude"]), math.radians(a["longitude"])
    lat2, lon2 = math.radians(b["latitude"]), math.radians(b["longitude"])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(h))


def nearby_tickets(tickets, team, phone):
    """Open tickets of the same team with a report sent from close by: the two phones' accuracy
    circles overlap. Used when the new message names no place, so Duplicates can still compare."""
    if not phone or phone.get("latitude") is None:
        return []
    found = []
    for ticket in tickets:
        if ticket.get("status") != "open" or ticket.get("team") != team or not ticket.get("location"):
            continue
        for report in ticket.get("reports", []):
            other = report.get("location")
            if other and other.get("latitude") is not None:
                reach = (phone.get("accuracy_m") or 0) + (other.get("accuracy_m") or 0)
                if metres_apart(phone, other) <= reach:
                    found.append(ticket)
                    break
    return found


def find_ticket(tickets, ticket_id):
    for ticket in tickets:
        if ticket["id"] == ticket_id:
            return ticket
    return None


def new_ticket(tickets, text, language, team, urgency, details, status="open"):
    """A new ticket in the README format. text is the REDACTED English text (Duplicates compares it)."""
    return {
        "id": "T-" + str(len(tickets) + 1).zfill(4),
        "status": status,
        "team": team,
        "urgency": urgency,
        "language": language,
        "text": text,
        "location": details.get("location"),
        "when": details.get("when"),
        "crew_needs": details.get("crew_needs"),
        "report_count": 0,          # becomes 1 when the first report is added
        "reports": [],
    }


def add_report(ticket, message):
    """Adds the message exactly as it came in. The reply is filled in once it is written."""
    report = {
        "time": message.get("time"),
        "sender": message.get("sender"),
        "location": message.get("location"),
        "message": message.get("message"),
        "reply": None,
        "contact": None
    }
    ticket["reports"].append(report)
    ticket["report_count"] = len(ticket["reports"])
    return report


def is_city_problem(text):
    """Asks the LLM whether the message reports a problem a city team can fix (a "report")
    or is something else (an "unusual" message, such as a weather question or a wrong number)."""
    if match_policy_request(text):
        return True

    prompt = f"""<instruction>You sort text messages sent to Tacoma FIRST 311, the city service line.
Decide if this is a local problem to report or a request for a city service. Include requests phrased as questions.</instruction>
<context>A report: a pothole, a street light out, a broken sign, trash or dumping, a tree or plant problem,
graffiti, an animal problem, noise, a crime or safety problem, a question about the 311 service itself,
or a follow-up about an earlier report. Checking a building permit, reporting an off-leash dog,
or asking how to report property stolen in the city are also valid service requests.
Not a report: weather, sports, jokes, greetings only, messages sent to the wrong number, general questions
that are not about the city's services, or anything with no problem in it.</context>
<examples>Message: The street light outside my house is out.
Output: {{"city_problem": true}}
Message: Can you tell me who wins the game tonight?
Output: {{"city_problem": false}}
Message: Hey mom, I'll be home late.
Output: {{"city_problem": false}}</examples>
<output_format>Return only {{"city_problem": true}} or {{"city_problem": false}}.</output_format>
<query>Message: {text}
Output:</query>"""
    for _ in range(3):
        output = ollama.generate(model="llama3.2", prompt=prompt, format="json",
                                 options={"num_predict": 100, "temperature": 0})
        response = output["response"] if isinstance(output, dict) else output.response
        answer = read_json(response)
        if isinstance(answer.get("city_problem"), bool):
            return answer["city_problem"]
    raise ValueError("The LLM did not answer true or false after 3 tries.")


def checked_reply(ticket, already_reported):
    """Writes a reply and fact checks it. Tries once more without the unsupported sentences,
    then uses the fixed reply."""
    reply = write_reply(ticket, already_reported)
    result = check_reply(reply, ticket)
    if not result["supported"]:
        unsupported = []
        for claim in result["claims"]:
            if claim["source"] is None:
                unsupported.append(claim["claim"])
        reply = write_reply(ticket, already_reported, unsupported)
        result = check_reply(reply, ticket)
        if not result["supported"]:
            reply = fixed_reply(ticket)
    return reply


# ---------------------------------------------------------------------------
# One message

def analyze_report(message):
    """Analyze one message without saving a ticket."""
    original = message.get("message") or ""
    fallback_language = "Chinese" if has_chinese_prose(original) else "English"
    inbound = safe(
        "Language", translate_inbound, original,
        default={"language": fallback_language, "english": original, "back_translation": None},
    )
    english = inbound["english"]
    redacted = safe("Privacy", redact, english, default=None)
    text = redacted["redacted_text"] if redacted else basic_redact(english)

    sorted_report = None
    details = None
    if safe("Private request check", is_private_request, english, default=False):
        kind = "private_request"
    elif safe("Unusual message check", is_city_problem, text, default=True):
        kind = "report"
        sorted_report = safe(
            "Sorter", sort_report, text,
            default={"team": "customer_service", "urgency": "normal"},
        )
        details = safe(
            "Details", extract_details, text,
            default={"location": None, "when": None, "crew_needs": None},
        )
        for key in ("location", "when", "crew_needs"):
            if details.get(key) == "":
                details[key] = None
        if is_vague_location(details.get("location")):
            # "outside my house" doesn't tell the crew where to go: use a street name, or ask.
            details["location"] = street_names(text)
    else:
        kind = "unusual"

    return {
        "kind": kind,
        "language": inbound["language"],
        "text": text,
        "sorted_report": sorted_report,
        "details": details,
    }

def submit_report(message, analysis, ask_for_contact=False):
    """Create or update a ticket and return the resident's reply."""
    kind = analysis["kind"]
    language = analysis["language"]
    text = analysis["text"]
    sorted_report = analysis["sorted_report"]
    details = analysis["details"]
    tickets = load_data("tickets.json")

    if kind != "report":
        # Saved as its own ticket with team null, so staff can see it. Fixed reply, no fact check needed.
        empty = {"location": None, "when": None, "crew_needs": None}
        ticket = new_ticket(tickets, text, language, None, None, empty, status="closed")
        tickets.append(ticket)
        report = add_report(ticket, message)
        reply = PRIVATE_REPLY if kind == "private_request" else UNUSUAL_REPLY
        already_reported = False
    else:
        team = sorted_report["team"]
        policy_match = match_policy_request(text)
        candidates = tickets
        if policy_match:
            # Separate clearly different service types even when they share a department.
            candidates = [
                item for item in tickets
                if match_policy_request(item.get("text") or "") in (None, policy_match)
            ]
        duplicate = safe("Duplicates", find_duplicate, text, team,
                         details.get("location"), candidates, default={"duplicate_of": None})
        ticket = find_ticket(tickets, duplicate.get("duplicate_of")) if duplicate else None
        if ticket is None and details.get("location") is None:
            # No place in the message: ask Duplicates about open tickets sent from nearby phones.
            for nearby in nearby_tickets(candidates, team, message.get("location")):
                duplicate = safe("Duplicates", find_duplicate, text, team, nearby["location"],
                                 [nearby], default={"duplicate_of": None})
                if duplicate and duplicate.get("duplicate_of"):
                    ticket = nearby
                    break
        already_reported = ticket is not None
        if already_reported:
            # A later report can fill in what the first one left out.
            for key in ("location", "when", "crew_needs"):
                if ticket.get(key) is None and details.get(key) is not None:
                    ticket[key] = details[key]
        else:
            ticket = new_ticket(tickets, text, language, sorted_report["team"],
                                sorted_report["urgency"], details)
            tickets.append(ticket)

        # The new report goes in BEFORE the reply: Reply and Fact Checking read its time.
        report = add_report(ticket, message)
        # Optional contact collection
        if ask_for_contact and kind == "report":
            report["contact"] = collect_contact()
        reply = safe("Reply", checked_reply, ticket, already_reported, default=None)
        if reply is None:
            reply = fixed_reply(ticket)
        if sorted_report.get("urgency") == "emergency":
            reply = EMERGENCY_LINE + " " + reply

    # 5. Language: the reply in the resident's language (English if translation fails).
    translated = safe("Language", translate_reply, reply, language, default=None)
    sent = translated["translated_reply"] if translated else reply
    if has_contact_details(sent):
        sent = fixed_reply(ticket) if kind == "report" else reply
        if has_contact_details(sent):
            sent = "Thank you for your message."

    # 6. Save the exact reply that was sent.
    report["reply"] = sent
    save_data("tickets.json", tickets)
    label = "added to " + ticket["id"] if already_reported else ticket["id"]
    print(f"[{kind} | {label} | {ticket['team']} | {ticket['urgency']} | {ticket['location']} "
          f"| reports: {ticket['report_count']}]")
    return sent

def process_message(message, ask_for_contact=False):
    analysis = analyze_report(message)
    return submit_report(message, analysis, ask_for_contact=ask_for_contact)


def list_tickets_for_sender(sender):
    if not sender:
        return []

    return [
        {
            "id": ticket["id"],
            "status": ticket.get("status"),
            "team": ticket.get("team"),
        }
        for ticket in load_data("tickets.json")
        if any(
            report.get("sender") == sender
            for report in ticket.get("reports", [])
        )
    ]

def run_file(path):
    """Sends every message in a JSON file, in order."""
    with open(path, encoding="utf-8") as file:
        messages = json.load(file)
    for number, message in enumerate(messages, start=1):
        print(f"\n> Message {number} ({message.get('time')}): {message.get('message')}")
        print(process_message(message))   # automatic: no questions typed in the terminal


def typed_message(text):
    """A message typed in the terminal, in the README format (no sender or phone location)."""
    return {"time": datetime.now().strftime("%Y-%m-%d %H:%M"), "sender": None,
            "location": None, "message": text}


def main_phase2(path=None):
    """The Phase 2 assistant, unchanged: one message in, one reply out, saved straight away.
    With a file, it sends every message in it automatically (python main.py phase2 data/test_messages.json).
    Without one, you type messages: "demo" sends data/cases.json, "quit" stops."""
    if path:
        run_file(path)
        return
    print("CityLink 311 (Phase 2). Type a report, demo, or quit.")
    while True:
        text = input("\n> ").strip()
        if text.lower() in ("quit", "exit"):
            break
        if not text:
            continue
        if text.lower() == "demo":
            for case in load_data("cases.json")["cases"]:
                print("\n> " + case["report"])
                print(process_message(typed_message(case["report"])))
            continue
        print(process_message(typed_message(text), ask_for_contact=True))


def main_phase3():
    """The Phase 3 chatbot in the terminal (the same flow as the website, app.py): it asks for anything
    missing with ollama.chat(), shows the draft, and saves it only when you type confirm."""
    import chatbot
    print("CityLink 311 chatbot. Describe a city problem in any language.")
    print("Commands: /reports shows your reports, /new starts a new report, /quit stops.")
    phone = None
    while phone is None:
        digits = re.sub(r"\D", "", input("Your phone number (links your reports): "))
        phone = digits if len(digits) >= 10 else None
        if phone is None:
            print("Please enter a phone number with at least 10 digits.")
    state = chatbot.new_state(phone)
    while True:
        text = input("\nYou: ").strip()
        command = text.lower()
        if command in ("/quit", "quit", "exit"):
            break
        if command == "/new":
            chatbot.cancel(state)
            print("CityLink: New report. What problem would you like to report?")
            continue
        if command == "/reports":
            mine = chatbot.my_tickets(phone)
            if not mine:
                print("CityLink: You have no reports yet.")
            for info in mine:
                print(f"  {info['id']} | {info['team']} | {info['stage_label']} | {info['location'] or '-'}")
                for update in info["history"]:
                    print(f"      {update['time']} {update['stage']}" + (f": {update['note']}" if update["note"] else ""))
            continue
        if state["draft"] is not None:
            if command == "confirm":
                try:
                    reply, ticket_id = chatbot.confirm(state)
                    print(f"CityLink: Sent. Your ticket number is {ticket_id}.\nCityLink: {reply}")
                except ValueError as error:
                    print(f"CityLink: {error}")
            elif command == "edit":
                where = input("Where (Enter keeps it): ").strip()
                when = input("When (Enter keeps it): ").strip()
                draft = chatbot.edit_draft(state, location=where or None, when=when or None) \
                    if (where or when) else chatbot.public_draft(state["draft"])
                show_draft(draft)
            elif command == "cancel":
                chatbot.cancel(state)
                print("CityLink: Your draft was discarded. Nothing was sent.")
            else:
                print("CityLink: Please type confirm, edit or cancel.")
            continue
        result = chatbot.chat(state, text)
        for message in result["messages"]:
            print("CityLink: " + ("[!] " if message["kind"] == "emergency" else "") + message["text"])
        if result["ready"]:
            show_draft(result["draft"])


def show_draft(draft):
    print("\n--- Please check your report (not sent yet) ---")
    print(f"Problem: {draft['text']}")
    print(f"Where:   {draft['location'] or '-'}")
    print(f"When:    {draft['when'] or '-'}")
    if draft.get("crew_needs"):
        print(f"Crew needs to: {draft['crew_needs']}")
    print("Contact for staff: " + ("provided (only staff can see it)" if draft["has_contact"] else "not given"))
    print("Type confirm, edit or cancel.")


def main():
    """python main.py phase2 [file]   the Phase 2 assistant (a file runs automatically)
    python main.py <file>.json        the same as phase2 with that file
    python main.py phase3             the Phase 3 chatbot (also: python main.py)"""
    args = sys.argv[1:]
    if args and args[0].lower() == "phase2":
        main_phase2(args[1] if len(args) > 1 else None)
    elif args and args[0].lower().endswith(".json"):
        main_phase2(args[0])
    else:
        main_phase3()


if __name__ == "__main__":
    main()
