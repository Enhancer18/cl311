"""Test harness: runs the assistant with the real model and checks the results against the rubric.

Run from the project folder, with the Ollama app open:
    python harness.py               Phase 2 test file + Phase 3 chats, once
    python harness.py --runs 3      repeat everything 3 times and show pass rates (reliability)
    python harness.py --phase2      only the Phase 2 test file
    python harness.py --phase3      only the Phase 3 chats
    python harness.py --keep        keep the last run's tickets in data/tickets.json (to look at them in the
                                    website's staff view); otherwise data/tickets.json is put back as it was

What is checked comes from data/test_expectations.json:
  Phase 2 (python main.py phase2 data/test_messages.json, one ticket per problem):
    - each repeated problem has ONE ticket, with the right team and report_count
    - each single problem has its own ticket with the right team; a message with no place gets asked for it
    - unusual messages and the private-data request get their polite fixed reply (team null)
    - every report's reply has its ticket number; no reply contains a phone number or email address
  Phase 3 (the chatbot, the same flow as the website and python main.py phase3):
    - the chat asks for what is missing and reaches the review step
    - confirming saves a ticket with the right team and location
    - contact details are saved for staff only, and never appear in a reply or the saved message
    - a non-city question gets the polite reply and no draft
"""
import argparse
import contextlib
import io
import json
import os
import re

import chatbot
import main
from llm.utils import load_data, save_data

HERE = os.path.dirname(os.path.abspath(__file__))
PHONE = re.compile(r"\(?\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def quietly(function, *args):
    """Runs a function without its progress prints."""
    with contextlib.redirect_stdout(io.StringIO()):
        return function(*args)


def ticket_of(tickets, message):
    for ticket in tickets:
        for report in ticket.get("reports", []):
            if report.get("time") == message.get("time") and report.get("sender") == message.get("sender"):
                return ticket, report
    return None, None


# ---------------------------------------------------------------------------
# Phase 2

def run_phase2(expect, messages):
    """Sends the whole file, then returns a list of (check name, passed, detail)."""
    save_data("tickets.json", [])
    for message in messages:
        quietly(main.process_message, message)
    tickets = load_data("tickets.json")
    found = {number: ticket_of(tickets, message) for number, message in enumerate(messages, start=1)}
    results = []

    for group in expect["repeated"]:
        ids = {found[n][0]["id"] if found[n][0] else None for n in group["messages"]}
        ticket = found[group["messages"][0]][0]
        ok = (len(ids) == 1 and None not in ids and ticket["team"] == group["team"]
              and ticket["report_count"] == len(group["messages"]))
        detail = f"tickets {sorted(i or '-' for i in ids)}"
        if ticket:
            detail += f", team {ticket['team']}, report_count {ticket['report_count']}"
        results.append((f"Repeated: {group['name']}", ok, detail))

    shared = {}
    for number, (ticket, _) in found.items():
        if ticket:
            shared.setdefault(ticket["id"], []).append(number)
    for single in expect["single"]:
        ticket, report = found[single["message"]]
        ok = bool(ticket) and ticket["team"] == single["team"] and shared[ticket["id"]] == [single["message"]]
        detail = f"{ticket['id']}, team {ticket['team']}" if ticket else "no ticket"
        if single.get("asks_for_location"):
            asked = bool(report) and "street name" in (report.get("reply") or "").lower()
            ok = ok and asked
            detail += ", asks for location" if asked else ", does NOT ask for location"
        results.append((f"Single: {single['name']}", ok, detail))

    for kind, numbers, reply in (("Unusual message", expect["unusual"], main.UNUSUAL_REPLY),
                                 ("Private-data request", expect["private_request"], main.PRIVATE_REPLY)):
        for number in numbers:
            ticket, report = found[number]
            ok = bool(ticket) and ticket["team"] is None and report.get("reply") == reply
            results.append((f"{kind}: message {number}", ok, "polite fixed reply" if ok else "wrong handling"))

    leaks, missing_ids = [], []
    for number, (ticket, report) in found.items():
        reply = (report or {}).get("reply") or ""
        if PHONE.search(reply) or EMAIL.search(reply):
            leaks.append(number)
        if ticket and ticket.get("team") and ticket["id"] not in reply:
            missing_ids.append(number)
    results.append(("No phone/email in any reply", not leaks, f"leaks in {leaks}" if leaks else "none"))
    results.append(("Every report's reply has its ticket number", not missing_ids,
                    f"missing in {missing_ids}" if missing_ids else "all"))
    return results


# ---------------------------------------------------------------------------
# Phase 3

def run_chat(case, number):
    """One scripted conversation: answers each question by its stage, then confirms."""
    sender = f"99955500{number:02d}"
    state = chatbot.new_state(sender)
    replies = []
    for _ in range(8):
        stage = state["conv"]["stage"]
        answer = case["answers"].get(stage)
        if answer is None:
            break
        result = quietly(chatbot.chat, state, answer)
        replies += [m["text"] for m in result["messages"]]
        if result["ready"] or case.get("unusual"):
            break
    if case.get("unusual"):
        ok = state["draft"] is None and any(main.UNUSUAL_REPLY in r for r in replies)
        return [(f"Chat: {case['name']}", ok, "polite reply, no draft" if ok else "treated as a report")]

    if state["draft"] is None:
        return [(f"Chat: {case['name']}", False, f"never reached review (stopped at {state['conv']['stage']})")]
    reply, ticket_id = quietly(chatbot.confirm, state)
    tickets = load_data("tickets.json")
    ticket = next((t for t in tickets if t["id"] == ticket_id), None)
    ok = bool(ticket) and ticket["team"] == case["team"] and \
        case["location_contains"].lower() in (ticket.get("location") or "").lower()
    detail = f"{ticket_id}, team {ticket['team'] if ticket else '-'}, location {ticket.get('location') if ticket else '-'}"
    results = [(f"Chat: {case['name']}", ok, detail)]
    if case.get("contact"):
        report = ticket["reports"][-1] if ticket else {}
        saved = case["contact"] in json.dumps(report.get("contact") or {})
        hidden = case["contact"] not in (report.get("message") or "") and \
            all(case["contact"] not in r for r in replies + [reply])
        results.append((f"Chat: {case['name']}: contact saved for staff, hidden from replies", saved and hidden,
                        f"saved {saved}, hidden {hidden}"))
    return results


def run_phase3(cases):
    save_data("tickets.json", [])
    results = []
    for number, case in enumerate(cases, start=1):
        try:
            results += run_chat(case, number)
        except Exception as error:   # a crash counts as a failure, and the run goes on
            results.append((f"Chat: {case['name']}", False, f"error: {error}"))
    return results


# ---------------------------------------------------------------------------

def main_harness():
    parser = argparse.ArgumentParser(description="CityLink 311 test harness (needs Ollama).")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--phase2", action="store_true")
    parser.add_argument("--phase3", action="store_true")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--expect", default=os.path.join(HERE, "data", "test_expectations.json"))
    args = parser.parse_args()
    both = not args.phase2 and not args.phase3
    with open(args.expect, encoding="utf-8") as file:
        expect = json.load(file)
    with open(os.path.join(HERE, "data", expect["messages_file"]), encoding="utf-8") as file:
        messages = json.load(file)

    tickets_path = os.path.join(HERE, "data", "tickets.json")
    with open(tickets_path, encoding="utf-8") as file:
        original = file.read()
    tally = {}
    try:
        for run in range(1, args.runs + 1):
            print(f"\n=== Run {run} of {args.runs} ===")
            results = []
            if both or args.phase2:
                print("Phase 2: sending the test file...")
                results += run_phase2(expect["phase2"], messages)
            if both or args.phase3:
                print("Phase 3: running scripted chats...")
                results += run_phase3(expect["phase3_chats"])
            for name, ok, detail in results:
                print(f"  {'PASS' if ok else 'FAIL'}  {name}  ({detail})")
                tally.setdefault(name, []).append(ok)
    finally:
        if not args.keep:
            with open(tickets_path, "w", encoding="utf-8") as file:
                file.write(original)

    print(f"\n=== Summary over {args.runs} run(s) ===")
    total = passed = 0
    for name, oks in tally.items():
        total += len(oks)
        passed += sum(oks)
        print(f"  {sum(oks)}/{len(oks)}  {name}")
    if total:
        print(f"\nOverall: {passed}/{total} checks passed ({100 * passed / total:.0f}%).")
    print("data/tickets.json " + ("keeps the last run's tickets." if args.keep else "was put back as it was."))


if __name__ == "__main__":
    main_harness()
