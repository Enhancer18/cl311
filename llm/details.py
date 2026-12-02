"""CL311.D Details: pulls out the details a crew needs from a report.

Function: extract_details(report)

Input:
    report (str): the report in English, with personal details hidden.
    Sample: "Street light out at the corner of Pine and N 3rd since Monday."

Output (dict):
    location (str or None): the street, address, crossing or landmark, copied from the report.
    when (str or None): a time or date copied from the report.
    crew_needs (str): a short phrase that says what work the crew must do.
    Sample: {"location": "corner of Pine and N 3rd", "when": "since Monday", "crew_needs": "street light repair"}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/details.py      Score it: python3 score.py details
"""
import ollama

# This lets the file work both as "python3 llm/details.py" and as "from llm.details import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json


instruction = """You are an information extraction assistant
for Tacoma's 311 service.

Extract the incident location, time, and required crew work.

Before extracting the location, decide whether the report
actually tells a city worker WHERE to go.

If the report only describes WHAT is broken or WHAT happened,
but gives no identifiable place, location must be null.

Do not invent missing information."""




context = """Rules:
1. Identify where the reported problem happened, not where the resident lives.
2. A valid location must identify a place, such as a street,
   address, intersection, named landmark, or identifiable place reference.
3. A damaged object alone is not a location.
   Examples: traffic sign, utility pole, streetlight, fallen tree.
4. A problem or condition is not a location.
   Examples: blocking traffic, broken sidewalk, leaking water.
5. Relative directions without a reference place are not locations.
   Examples: on the left side, over there, nearby.
6. If no identifiable incident location is given, use JSON null.
   Do not invent or infer a location.
7. When a valid location exists, copy its exact continuous wording
   from the report. Preserve street names, numbers, and directions.
8. If multiple locations are given, copy one continuous phrase
   covering all locations when possible. Otherwise, prefer the
   most specific incident location.
9. Copy time expressions exactly. Use null when no time is given.
10. Describe the work needed in a short phrase.
11. Return only the requested JSON fields."""




examples = """Example 1:
Report: A damaged bench needs repair at Maple Square.
Output: {"location": "at Maple Square", "when": null, "crew_needs": "repair damaged bench"}

Example 2:
Report: A water pipe started leaking yesterday morning.
Output: {"location": null, "when": "yesterday morning", "crew_needs": "repair leaking water pipe"}

Example 3:
Report: A broken fence is causing a safety problem.
Output: {"location": null, "when": null, "crew_needs": "repair broken fence"}

Example 4:
Report: A damaged railing is on the right side.
Output: {"location": null, "when": null, "crew_needs": "repair damaged railing"}

Example 5:
Report: Several storm drains are blocked along Birch Road between Hill St and Lake Ave.
Output: {"location": "along Birch Road between Hill St and Lake Ave", "when": null, "crew_needs": "clear blocked storm drains"}"""




output_format = """Return exactly one valid JSON object with these three keys:
{
    "location": null,
    "when": null,
    "crew_needs": "short description of required work"
}

Replace null with an exact phrase from the report when a location or time exists.
Use JSON null without quotes when the location or time is missing.
crew_needs must always be a string.
Do not add extra keys, explanations, or Markdown."""



def build_prompt(report):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Report: {report}
Output:</query>"""
    return prompt




def verify_location(report, location):
    # Check whether the extracted location is where the incident happened.
    verification_prompt = f"""You are verifying a location extracted from a city service report.

A valid location tells the city crew where the reported problem happened.
It can be a street, address, intersection, landmark, or identifiable place.

Check the candidate location against the original report.

Rules:
1. Accept a location that identifies where the incident happened.
2. Reject a damaged object, problem description, or vague direction.
3. Reject a resident's home or travel route if unrelated to the incident.
4. A location may contain multiple streets or landmarks.
5. Judge the meaning of the candidate in the report, not just its words.

Report: {report}
Candidate location: {location}

Return only a JSON object:
{{"valid_location": true}}

Use true if the candidate is a valid incident location.
Use false otherwise."""


    # Retry if the model returns an invalid JSON response.
    for _ in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=verification_prompt,
            format="json",
            options={"num_predict": 100}
        )

        # Read the response from either an object or a dictionary.
        if isinstance(output, dict):
            response_text = output["response"]
        else:
            response_text = output.response

        answer = read_json(response_text)

        # Only accept a real Boolean value.
        if (isinstance(answer, dict)
                and "valid_location" in answer
                and isinstance(answer["valid_location"], bool)):
            return answer["valid_location"]

    raise ValueError("Could not verify the extracted location")






def extract_details(report):
    # Build the prompt for extracting location, time, and crew needs.
    prompt = build_prompt(report)
    tries = 0

    while tries < 3:
        # Ask the LLM to extract details in JSON format.
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500}
        )

        # Read the response from Ollama.
        if isinstance(output, dict):
            response_text = output["response"]
        else:
            response_text = output.response

        answer = read_json(response_text)
        tries += 1

        # Check the required keys and data types.
        if not (
            isinstance(answer, dict)
            and "location" in answer
            and "when" in answer
            and "crew_needs" in answer
            and isinstance(answer["crew_needs"], str)
            and (isinstance(answer["location"], str)
                 or answer["location"] is None)
            and (isinstance(answer["when"], str)
                 or answer["when"] is None)
        ):
            continue

        location = answer["location"]
        when = answer["when"]
        crew_needs = answer["crew_needs"]

        # Convert missing values into Python None.
        if isinstance(location, str):
            location = location.strip()
            if location.lower() in ("", "null", "none"):
                location = None

        if isinstance(when, str):
            when = when.strip()
            if when.lower() in ("", "null", "none"):
                when = None

        # Verify the extracted location using the original report.
        if location is not None:
            valid_location = verify_location(report, location)
            

            if not valid_location:
                location = None

        # Return the three required fields.
        return {
            "location": location,
            "when": when,
            "crew_needs": crew_needs
        }

    # Stop if all three extraction attempts fail.
    raise ValueError("Could not extract valid details after 3 tries")





if __name__ == "__main__":
    report = input("Report: ")
    result = extract_details(report)
    print(result)
