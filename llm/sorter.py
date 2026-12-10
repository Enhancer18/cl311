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
- public_works: roads, potholes, traffic signs including missing or damaged stop signs, traffic signals, cracks and damage in sidewalks, street lights, flooding or damage from storm drains and sewer pipes, water leaks and runoff in the street.
- environmental_services: garbage and recycling pickup, illegal dumping of garbage, couches or appliances left on public property, litter, debris, leaves and dirt in the street, catch basins clogged with leaves, special street sweeping requests, graffiti cleanup, air or water pollution.
- planning_development: building permits, construction without permits, zoning, land use, building inspections and inspection requests, code violations on properties, plants, grass, or tree branches growing over or into a sidewalk or street, fallen trees and fallen branches, any tree problem, even when the sidewalk or street is mentioned.
- animal_control: stray or injured animals, animal bites, aggressive animal behavior, animals chasing or threatening people, animal noise or nuisance, dead animals on the road.
- police: crime, theft, stolen property, break-ins, vandalism, arson or fires set on purpose to any object or property, including trash, garbage bins, and dumpsters, threats made by humans against other people, suspicious people or vehicles, abandoned cars, parking enforcement, noise complaints about people, traffic accidents.
- customer_service: questions, general requests, online account or submission problems, billing, anything that does not clearly fit another team. A follow-up on an earlier report goes to the team that handles that problem.
Urgency (use these exact words):
- emergency: a danger to life or property right now, such as a fire, gas smell, downed power line, serious injury, or a crash blocking traffic.
- high: a serious hazard that is not an immediate threat, such as a large pothole in a busy lane or a broken traffic signal.
- normal: a problem that needs a fix soon but is not dangerous, such as a damaged sign or a missed pickup.
- low: a cosmetic or routine issue, such as graffiti, litter, or a general question.
Rules:
- If a plant, grass, or tree branch is growing over or into a sidewalk or street, choose planning_development, even though a sidewalk or street is mentioned.
- Any tree problem, including a fallen tree or a fallen or broken branch blocking a sidewalk or street, is planning_development, not public_works.
- If a person intentionally starts a fire, vandalizes, steals, or threatens someone, choose police, no matter what object is involved. Leaving items on public property is not a crime for this rule: choose environmental_services.
- If a report mentions another team only as background, choose the team that fixes the underlying problem.
- If a report fits two teams, choose the team that would fix the problem.
- If the report is unclear, choose customer_service and normal.
"""

examples = """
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
    # TODO: write this function. The docstring at the top of this file is the contract.
    # Steps: build the prompt, call ollama.generate(model="llama3.2", prompt=prompt,
    # format="json", options={"num_predict": 500}), turn output.response into a dict
    # with read_json, check it, and ask again (up to 3 tries) if you can't use it.
    # Then return the dict the contract describes.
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
