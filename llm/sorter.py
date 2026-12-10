"""CL311.A Sorter: decides which city team gets each report, and how urgent it is.

Function: sort_report(report)

Input:
    report (str): the report in English, with personal details hidden.
    Sample: "Stop sign down at N 8th St and Pine."

Output (dict):
    team (str): public_works, environmental_services, planning_development,
                animal_control, police or customer_service.
    urgency (str): emergency, high, normal or low.
    Sample: {"team": "public_works", "urgency": "high"}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/sorter.py      Score it: python3 score.py sorter
"""
import ollama

# This lets the file work both as "python3 llm/sorter.py" and as "from llm.sorter import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json

TEAMS = ["public_works", "environmental_services", "planning_development",
         "animal_control", "police", "customer_service"]
URGENCIES = ["emergency", "high", "normal", "low"]

instruction = """You are a classifier for CityLink311, a Tacoma 311 service line. Read the report and choose the city team and urgency, using only the rules in context. Reply with JSON only."""

context = """Teams (use these exact names):
- public_works: potholes and street repairs, streetlights, traffic signals, missing or damaged traffic signs, proposed traffic sign changes, damaged sidewalks, alley grading and maintenance, broken pedestrian buttons or crossing beacons, intersection visibility, neighborhood traffic calming (including speed humps), parking problems (including vehicles blocking access), and missing or damaged road guardrails, barriers or fences. Also handles street flooding, damaged drainage or sewer infrastructure, and water leaks or runoff in the street.
- environmental_services: illegal dumping and debris on public property, garbage and recycling collection and other solid waste services, special street sweeping, missing manhole or storm drain covers, spills and water pollution, and catch basins clogged with leaves.
- planning_development: plants growing into a sidewalk or street, overgrown plants on private property, tree problems (including fallen trees and broken branches blocking a sidewalk or street), garbage or debris on private property, graffiti on buildings or private property, permits and construction concerns, zoning, building inspections, and property code violations.
- animal_control: animal problems, including stray, injured or aggressive animals, bites, animal nuisance or noise, dead animals, and leash law violations.
- police: noise complaints about people and general police issues, including theft, break-ins, threats, vandalism in progress, intentionally set fires, abandoned vehicles, and traffic accidents.
- customer_service: general city service questions, online account or submission problems, billing, and unclear requests. Route a follow-up about an unresolved service issue to the team responsible for that issue.
Urgency (use these exact words):
- emergency: a danger to life or property right now, such as a fire, gas smell, downed power line, serious injury, or a crash blocking traffic.
- high: a serious hazard that is not an immediate threat, such as a large pothole in a busy lane or a broken traffic signal.
- normal: a problem that needs a fix soon but is not dangerous, such as a damaged sign or a missed pickup.
- low: a cosmetic or routine issue, such as graffiti, litter, or a general question.
Rules:
- Classify the requested service. Requests to change a sign, slow neighborhood traffic, or address a parking obstruction go to public_works, even if phrased as questions or complaints about drivers.
- Street sweeping and replacement of missing manhole or storm drain covers go to environmental_services wherever the issue is on the street. Street flooding or structural damage to drainage infrastructure goes to public_works.
- For dumped garbage or debris, use the property where it has accumulated: environmental_services for public property and planning_development for private property. Requests for routine household collection go to environmental_services.
- Route graffiti removal from buildings or private property and vegetation growing into a sidewalk or street to planning_development. Route reports of theft or stolen property to police, including bicycle theft and requests to file a theft report. Also route crimes in progress, threats, and intentional fires to police.
- If other issues are mentioned as background, choose the team responsible for the service being requested. If the request is unclear, choose customer_service and normal.
"""

examples = """
Report: The metal grate has disappeared from the storm drain beside the bus stop, leaving the drain uncovered.
Output: {"team": "environmental_services", "urgency": "high"}

Report: An empty private lot behind the shop is full of discarded furniture and trash bags. Could code enforcement check the lot?
Output: {"team": "planning_development", "urgency": "normal"}

Report: I locked my bike outside the train station this morning. When I came back the lock was cut and the bike was gone. Where do I report it?
Output: {"team": "police", "urgency": "normal"}

Report: Someone set fire to the mailbox at the end of our driveway last night.
Output: {"team": "police", "urgency": "high"}

Report: Water is pooling across the sidewalk on E 40th St by the bus stop, and it has been freezing overnight.
Output: {"team": "public_works", "urgency": "high"}

Report: A dog has been loose on Pacific Ave for an hour and it ran into the road.
Output: {"team": "animal_control", "urgency": "emergency"}

Report: Two cars are parked in the same spot on my block with no plates and no movement for three weeks.
Output: {"team": "police", "urgency": "low"}

Report: The recycling bin on our street has not been emptied for two weeks.
Output: {"team": "environmental_services", "urgency": "normal"}

Report: Someone is building a backyard shed with no permit next to my fence.
Output: {"team": "planning_development", "urgency": "normal"}

Report: A large branch broke off a tree and is lying across the sidewalk on N 30th St.
Output: {"team": "planning_development", "urgency": "high"}

Report: How do I change the name on my water bill?
Output: {"team": "customer_service", "urgency": "low"}

Report: A follow-up on my earlier complaint about a broken sign on Main St. Nothing has been done since the last report.
Output: {"team": "public_works", "urgency": "normal"}
"""

output_format = """Return only a JSON object with exactly two keys:
{"team": "<one of: public_works, environmental_services, planning_development, animal_control, police, customer_service>", "urgency": "<one of: emergency, high, normal, low>"}
Do not add any other keys or any text outside the JSON."""


def build_prompt(report):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Report: {report}
Output:</query>"""
    return prompt


def sort_report(report):
    prompt = build_prompt(report)
    for attempt in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500, "temperature": 0},
        )
        response_text = (
            output["response"] if isinstance(output, dict) else output.response
        )
        answer = read_json(response_text)
        if (isinstance(answer, dict)
                and answer.get("team") in TEAMS
                and answer.get("urgency") in URGENCIES):
            return {"team": answer["team"], "urgency": answer["urgency"]}
    raise ValueError("Could not get a usable team and urgency after 3 tries")


if __name__ == "__main__":
    report = input("Report: ")
    result = sort_report(report)
    print(result)
