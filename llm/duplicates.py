"""Phase 2 team tool: checks whether a new report repeats an open ticket.

Function: find_duplicate(report, team, location, tickets)

Input:
    report (str): the new report, with personal details hidden.
    team (str): the new report's team, from the Sorter.
    location (str or None): the new report's location, from Details.
    tickets (list of dict): saved tickets, each with id, status, team, location and text.
    Sample: "Street lights out on 64th near Pacific.", "public_works", "64th near Pacific",
            [{"id": "T-0002", "status": "open", "team": "public_works",
              "location": "64th from Pacific to McKinley", "text": "Street lights on 64th are out"}]

Output (dict):
    duplicate_of (str or None): the matching ticket's id, or None if there is no match.
    Sample: {"duplicate_of": "T-0002"}

The code keeps only open tickets for the same team on the same street (same_place in utils.py).
The LLM then chooses which of those tickets, if any, is the same problem.
Raises ValueError if the LLM's answer can't be used.
"""
import ollama

if __package__:
    from .utils import same_place, read_json
else:
    from utils import same_place, read_json

instruction = """Decide whether the new CityLink311 report describes
the same unresolved issue as one of the candidate tickets."""

context = """Match only when the issue and the specific location agree.
Different wording or reporting dates can describe the same issue.
A shared street name alone is insufficient. If unsure, choose 0."""

examples = """
Candidate 1: Pothole at S 19th St and Union Ave.
New report: A hole in the road at 19th and Union.
Output: {"ticket": 1}

Candidate 1: Pothole at S 19th St and Union Ave.
New report: The street light is out at 19th and Union.
Output: {"ticket": 0}
"""

output_format = """Return only a JSON object with one integer key, "ticket".
Use 0 for no match, or the 1-based number of the matching candidate."""


def build_prompt(report, location, candidates):
    numbered = ""
    number = 1
    for ticket in candidates:
        numbered = numbered + f"{number}. {ticket['text']} (Location: {ticket['location']})\n"
        number += 1
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Tickets:
{numbered}New report: {report} (Location: {location})
Output:</query>"""
    return prompt

def known_issue_type(text):
    wording = text.casefold().replace("-", " ")
    pothole = "pothole" in wording or "hole in the road" in wording
    streetlight = "street light" in wording or "streetlight" in wording

    if pothole == streetlight:
        return None
    return "pothole" if pothole else "streetlight"

def find_duplicate(report, team, location, tickets):
    candidates = [
        ticket
        for ticket in tickets
        if ticket.get("status") == "open"
        and ticket.get("team") == team
        and same_place(location, ticket.get("location"))
    ]
    
    report_type = known_issue_type(report)
    if report_type is not None:
        candidates = [
            ticket
            for ticket in candidates
            if known_issue_type(ticket["text"]) in (None, report_type)
        ]
        
    if not candidates:
        return {"duplicate_of": None}

    prompt = build_prompt(report, location, candidates)
    for _ in range(3):
        response = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500},
        )
        try:
            response_text = (
                response["response"] if isinstance(response, dict) else response.response)
            answer = read_json(response_text)
        except ValueError:
            continue

        if not isinstance(answer, dict) or set(answer) != {"ticket"}:
            continue

        number = answer["ticket"]
        if type(number) is not int or not 0 <= number <= len(candidates):
            continue
        if number == 0:
            return {"duplicate_of": None}
        return {"duplicate_of": candidates[number - 1]["id"]}

    raise ValueError("Duplicate detection did not return a valid candidate after 3 tries")


if __name__ == "__main__":
    tickets = [{"id": "T-0002", "status": "open", "team": "public_works",
                "location": "64th from Pacific to McKinley", "text": "Street lights on 64th are out"}]
    print(find_duplicate("Street lights out on 64th near Pacific.", "public_works", "64th near Pacific", tickets))
    print(find_duplicate("Pothole on Pearl St.", "public_works", "Pearl St", tickets))
