"""Phase 2 team tool: writes the reply that tells the resident what happens next.

Function: write_reply(ticket, already_reported=False, unsupported=None)

Input:
    ticket (dict): needs id, team and text (all str). Uses these too when they are there:
        location (str or None): None means the report gave no place, so the reply asks for one.
        reports (list of dict): each with "time", such as "2026-12-01 09:15". The first report's
            time is when the ticket was opened, and the LAST report's time is "now". So main.py
            must add the new report (at least its time) to ticket["reports"] before calling this.
    already_reported (bool): True if this report repeats an open ticket.
    unsupported (list of str or None): sentences from an earlier draft that Fact Checking could not back up.
    Sample: {"id": "T-0001", "team": "public_works", "text": "Stop sign down on N 8th St."}

Output (str): the reply in English.
    Sample: "Your ticket number is T-0001. Reports about missing or damaged traffic signs go to
             Public Works. The estimated completion time is 42 business days."

The LLM only chooses which policy line fits the report. The code copies that line into the reply,
so the reply never has words the policy does not have. The chosen line is saved in
ticket["policy_line"], and a repeated report reuses it, so every resident gets the same estimate. The code then adds, when they apply:
    - for a repeated report: how many business days ago the ticket was opened and how many are left,
      for example "This ticket was opened 3 business days ago, so about 2 business days are left (by 2026-12-08)."
    - for a report with no location: MISSING_LOCATION, so the resident knows what the crew still needs.
Fact Checking knows both kinds of sentence and checks them against the ticket.
This file also has fixed_reply(ticket), which returns a plain reply with no LLM call.
Raises ValueError if the LLM's answer can't be used.
"""
import re
from datetime import date, datetime, timedelta

import ollama

if __package__:
    from .sorter import match_policy_request
    from .utils import load_text, read_json
else:
    from sorter import match_policy_request
    from utils import load_text, read_json

TEAM_NAMES = {
    "public_works": "Public Works",
    "environmental_services": "Environmental Services",
    "planning_development": "Planning & Development Services",
    "animal_control": "Animal Control",
    "police": "Tacoma Police Department",
    "customer_service": "Tacoma FIRST 311",
}

# The fixed sentence added when the report gives no place. Fact Checking imports it.
MISSING_LOCATION = "Please reply with the street name or nearest cross street so the crew can find the problem."

instruction = """You help Tacoma FIRST 311, the city service line of Tacoma, Washington.
You get a resident's report and a numbered list of lines from the city policy.
Choose the ONE line that best matches the kind of problem in the report. Answer with JSON only."""

context = """Rules:
- Each line names a kind of request, such as potholes, street lights or tree problems.
  Pick the line whose request matches the main problem in the report.
- Match the meaning, not single words. A stop sign knocked over is a damaged traffic sign.
  A dog running loose without a leash is a leash law violation.
- If no line is a close match, pick the most general line for that team (for example
  "other solid waste requests" or "general police issues").
- Give the number of the line, not its words."""

examples = """Lines:
1. Reports about potholes and street repair go to Public Works. The estimated completion time is 5 business days.
2. Reports about a street light that is out go to Public Works. The estimated completion time is 10 business days.
3. Reports about sidewalk problems go to Public Works. The estimated completion time is 10 business days.
Report: The lamp post outside the library has been dark all week.
Output: {"line": 2}

Lines:
1. Reports about noise complaints go to Tacoma Police Department. The estimated completion time is 14 business days.
2. Reports about general police issues go to Tacoma Police Department. The estimated completion time is 10 business days.
Report: Someone keeps trying car door handles on our street at night.
Output: {"line": 2}"""

output_format = """Return only this JSON object, with no other text:
{"line": <the number of the line that fits the report>}"""


def build_prompt(ticket, lines):
    numbered = ""
    number = 1
    for line in lines:
        numbered = numbered + str(number) + ". " + line + "\n"
        number += 1
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Lines:
{numbered}Report: {ticket["text"]}
Output:</query>"""
    return prompt


# ---------------------------------------------------------------------------
# Dates: business days (Monday to Friday) between the first report and now.

def read_time(text):
    """Turns "2026-12-01 09:15" or "2026-12-01" into a date, or None if it can't."""
    if not isinstance(text, str):
        return None
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            pass
    return None


def business_days_between(start, end):
    """How many weekdays come after start, up to and including end. Holidays are not counted."""
    days = 0
    day = start
    while day < end:
        day = day + timedelta(days=1)
        if day.weekday() < 5:
            days += 1
    return days


def add_business_days(start, count):
    """The date that is count weekdays after start."""
    day = start
    while count > 0:
        day = day + timedelta(days=1)
        if day.weekday() < 5:
            count -= 1
    return day


def opened_and_now(ticket):
    """Returns (date the ticket was opened, date of the new message), or (None, None)."""
    reports = ticket.get("reports") or []
    if not reports:
        return None, None
    opened = read_time(reports[0].get("time"))
    today = read_time(reports[-1].get("time"))
    if opened is None or today is None or today < opened:
        return None, None
    return opened, today


def remaining_sentence(ticket, days):
    """The sentence about time left for a repeated report, or None if the dates are unknown."""
    opened, today = opened_and_now(ticket)
    if opened is None:
        return None
    passed = business_days_between(opened, today)
    left = days - passed
    if left > 0:
        due = add_business_days(today, left)
        return (f"This ticket was opened {days_text(passed)} ago, so about {days_text(left)} "
                f"{'is' if left == 1 else 'are'} left (by {due.isoformat()}).")
    return f"This ticket was opened {days_text(passed)} ago, so the estimated completion time has passed."


def days_text(count):
    """1 -> "1 business day", 3 -> "3 business days"."""
    return f"{count} business day" if count == 1 else f"{count} business days"


# ---------------------------------------------------------------------------

def team_lines(team):
    """The policy lines that name the team, such as every line that says "go to Public Works"."""
    name = TEAM_NAMES.get(team)
    if name is None:
        return []
    lines = []
    for line in load_text("policy.txt").splitlines():
        line = line.strip()
        if team == "customer_service":
            # General lines about the 311 service, not the title line of the file.
            if "Tacoma FIRST 311" in line and not line.startswith("Tacoma FIRST 311 policy"):
                lines.append(line)
        elif "go to " + name + "." in line:
            lines.append(line)
    return lines


def has_unsupported(line, unsupported):
    """True if any sentence of the line was flagged by Fact Checking."""
    for sentence in unsupported:
        if sentence.strip() and sentence.strip() in line:
            return True
    return False


def ask_llm(ticket, lines):
    """Asks the LLM which line fits the report. Returns the line. Tries 3 times."""
    prompt = build_prompt(ticket, lines)
    tries = 0
    while tries < 3:
        tries += 1
        output = ollama.generate(model="llama3.2", prompt=prompt, format="json",
                                 options={"num_predict": 500, "temperature": 0})
        response_text = (
            output["response"] if isinstance(output, dict) else output.response
        )
        answer = read_json(response_text)
        number = answer.get("line")
        if isinstance(number, str) and number.strip().isdigit():
            number = int(number.strip())
        if isinstance(number, int) and not isinstance(number, bool) and 1 <= number <= len(lines):
            return lines[number - 1]
    raise ValueError("The LLM did not give a line number from the list after 3 tries.")


def first_sentence(ticket, already_reported):
    if already_reported:
        return f"Your report was added to existing ticket {ticket['id']}."
    return f"Your ticket number is {ticket['id']}."


def write_reply(ticket, already_reported=False, unsupported=None):
    if unsupported is None:
        unsupported = []

    # 1. The policy lines for the ticket's team, without any line Fact Checking flagged.
    lines = []
    for line in team_lines(ticket.get("team")):
        if not has_unsupported(line, unsupported):
            lines.append(line)
    if not lines:
        return fixed_reply(ticket)

    # 2. The LLM picks the line. If there is only one, no LLM call is needed.
    #    A repeated report keeps the line chosen for the ticket's first report, so the
    #    estimate stays the same for every resident who reports this problem.
    if already_reported and ticket.get("policy_line") in lines:
        line = ticket["policy_line"]
    elif len(lines) == 1:
        line = lines[0]
    else:
        match = match_policy_request(ticket["text"])
        matching_line = next(
            (candidate for candidate in lines if match and candidate.startswith(f"Reports about {match[1]} go to ")),
            None,
        )
        line = matching_line or ask_llm(ticket, lines)
    ticket["policy_line"] = line
    parts = [first_sentence(ticket, already_reported), line]

    # 3. A repeated report: say how long ago the ticket was opened and how much time is left.
    found = re.search(r"estimated completion time is (\d+) business days", line)
    if already_reported and found:
        sentence = remaining_sentence(ticket, int(found.group(1)))
        if sentence and sentence not in unsupported:
            parts.append(sentence)

    # 4. No location in the report: ask for what the crew still needs.
    if ticket.get("location") is None and MISSING_LOCATION not in unsupported:
        parts.append(MISSING_LOCATION)

    return " ".join(parts)


def fixed_reply(ticket):
    # No LLM call: the ticket number and the team, plus the missing location if there is none.
    name = TEAM_NAMES.get(ticket.get("team"), "Tacoma FIRST 311")
    reply = f"Your ticket number is {ticket['id']}. {name} will review your report."
    if ticket.get("location") is None:
        reply = reply + " " + MISSING_LOCATION
    return reply


if __name__ == "__main__":
    ticket = {"id": "T-0001", "team": "public_works", "text": "Stop sign down on N 8th St.",
              "location": "N 8th St"}
    print(write_reply(ticket))
    ticket = {"id": "T-0003", "team": "public_works", "location": "S 19th St near Union Ave",
              "text": "There is a big pothole on S 19th St near Union Ave.",
              "reports": [{"time": "2026-12-01 09:15"}, {"time": "2026-12-04 17:30"}]}
    print(write_reply(ticket, already_reported=True))
    ticket = {"id": "T-0004", "team": "public_works", "location": None,
              "text": "The street light outside my house is out."}
    print(write_reply(ticket))
