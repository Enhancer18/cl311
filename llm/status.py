"""Phase 3 (Parts C and D): ticket stages, staff updates and what a resident may see.

A ticket moves through four stages: Open -> Assigned -> In Progress -> Closed.
    ticket["stage"]          "open" | "assigned" | "in_progress" | "closed"
    ticket["status"]         stays "open" until the stage is "closed". Phase 2 code (Duplicates and the
                             phone-location backup) adds new reports only to "open" tickets, so a ticket
                             that is Assigned or In Progress still collects repeat reports.
    ticket["updated_at"]     time of the last staff update, such as "2026-12-09 15:40"
    ticket["status_history"] list of {"stage", "time", "note"}: every staff update, oldest first

Functions:
    stage_of(ticket) -> str                      the ticket's stage, also for Phase 2 tickets with no "stage"
    update_stage(ticket_id, stage, note, now=None) -> dict
                                                 saves a staff update and returns the updated ticket
    public_ticket(ticket) -> dict                only the fields a resident may see about their own ticket
                                                 (no senders, contact details or other residents' messages)
Raises ValueError for an unknown ticket id or stage.
"""
from datetime import datetime

if __package__:
    from .utils import load_data, save_data
else:
    from utils import load_data, save_data

STAGES = ["open", "assigned", "in_progress", "closed"]
STAGE_LABELS = {"open": "Open", "assigned": "Assigned", "in_progress": "In Progress", "closed": "Closed"}
TEAM_LABELS = {
    "public_works": "Public Works",
    "environmental_services": "Environmental Services",
    "planning_development": "Planning & Development Services",
    "animal_control": "Animal Control",
    "police": "Tacoma Police Department",
    "customer_service": "Tacoma FIRST 311",
    None: "Not a city problem",
}


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def load_tickets():
    """All tickets. An empty or missing tickets.json counts as no tickets."""
    try:
        tickets = load_data("tickets.json")
    except (ValueError, OSError):
        return []
    return tickets if isinstance(tickets, list) else []


def stage_of(ticket):
    stage = ticket.get("stage")
    if stage in STAGES:
        return stage
    return "closed" if ticket.get("status") == "closed" else "open"


def find_ticket(tickets, ticket_id):
    for ticket in tickets:
        if ticket.get("id") == ticket_id:
            return ticket
    return None


def update_stage(ticket_id, stage, note="", now=None):
    """A staff member moves a ticket to a stage and (optionally) writes a progress note."""
    if stage not in STAGES:
        raise ValueError(f"Unknown stage: {stage}")
    tickets = load_tickets()
    ticket = find_ticket(tickets, ticket_id)
    if ticket is None:
        raise ValueError(f"No ticket {ticket_id}")
    time = now or now_text()
    ticket["stage"] = stage
    ticket["status"] = "closed" if stage == "closed" else "open"
    ticket["updated_at"] = time
    ticket.setdefault("status_history", []).append(
        {"stage": stage, "time": time, "note": (note or "").strip()})
    save_data("tickets.json", tickets)
    return ticket


def opened_at(ticket):
    reports = ticket.get("reports") or []
    return reports[0].get("time") if reports else None


def public_ticket(ticket):
    """What a resident sees about one of their own tickets."""
    return {
        "id": ticket.get("id"),
        "team": TEAM_LABELS.get(ticket.get("team"), ticket.get("team")),
        "stage": stage_of(ticket),
        "stage_label": STAGE_LABELS[stage_of(ticket)],
        "location": ticket.get("location"),
        "estimate": ticket.get("policy_line"),
        "opened": opened_at(ticket),
        "updated": ticket.get("updated_at") or opened_at(ticket),
        "report_count": ticket.get("report_count", 0),
        "history": [{"stage": STAGE_LABELS.get(h.get("stage"), h.get("stage")),
                     "time": h.get("time"), "note": h.get("note", "")}
                    for h in ticket.get("status_history", [])],
    }
