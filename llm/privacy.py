"""CL311.B Privacy: hides names, phone numbers and email addresses before the report is saved.

Function: redact(text)

Input:
    text (str): a report from a resident.
    Sample: "Pothole on N 8th St. Call me, Sam Lee, at 253-555-0199."

Output (dict):
    redacted_text (str): the text with each item replaced by [NAME], [PHONE] or [EMAIL].
                         Street names and places stay, because the crew needs them.
    items_hidden (int): how many items were hidden.
    Sample: {"redacted_text": "Pothole on N 8th St. Call me, [NAME], at [PHONE].", "items_hidden": 2}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/privacy.py      Score it: python3 score.py privacy
"""
import ollama
import re

# This lets the file work both as "python3 llm/privacy.py" and as "from llm.privacy import ...".
if __package__:
    from .utils import read_json
else:
    from utils import read_json

PLACEHOLDERS = {"names": "[NAME]", "phones": "[PHONE]", "emails": "[EMAIL]"}
# The LLM sometimes lists these words as names. They are never names, so never hide them.
NOT_NAMES = ["someone", "somebody", "anyone", "everyone", "nobody", "neighbor", "neighbors",
             "owner", "resident", "residents", "we", "they", "i", "me", "my"]


instruction = """You are a privacy-protection assistant.
Read the report and identify personal names, phone numbers, and email addresses.
Also identify places, including street names, street addresses, landmarks, and other location names.
Do not rewrite, summarize, or correct the report.
Return only the requested JSON object.
Be conservative: do not classify ordinary words, roles, or place names as personal names."""


context = """The report may contain personal information mixed with useful location information.

Return four lists:
- names: personal people's names, copied exactly as they appear.
- phones: phone numbers, copied exactly as they appear.
- emails: email addresses, copied exactly as they appear.
- places: streets, street names, addresses, landmarks, and other place names.

Rules:
1. Never list a street, address, landmark, or place as a personal name.
2. Do not list generic words such as Someone, Resident, Neighbor, Owner, or I as names.
3. Do not list pronouns or ordinary descriptions as names.
4. Only list actual personal names, not job titles or descriptions.
5. Preserve the original spelling, capitalization, punctuation, and spacing of every item.
6. Include all identifiable personal details, even when they appear inside a sentence.
7. When uncertain whether something is a person's name or a place, prefer treating it as a place.
8. The places list is used to protect location words from accidental redaction.
9. Pay special attention to names introduced by phrases such as
   "I'm", "I am", "my name is", "this is", and "contact me".
10. If a person identifies themselves by giving their first and last
    name, include the complete name in the names list.
11. Do not confuse a person's name with a street or place name.
12. Names may appear at the end of a report or immediately before
    a phone number."""


examples = """Example 1:
Report: Pothole on N 8th St. Call me, Sam Lee, at 253-555-0199.
Output:
{"names":["Sam Lee"],"phones":["253-555-0199"],"emails":[],"places":["N 8th St"]}

Example 2:
Report: The sidewalk near Fawcett Park is damaged. Contact Jordan Example at jordan@example.com.
Output:
{"names":["Jordan Example"],"phones":[],"emails":["jordan@example.com"],"places":["Fawcett Park"]}

Example 3:
Report: Someone reported a broken sign on Main Street.
Output:
{"names":[],"phones":[],"emails":[],"places":["Main Street"]}

Example 4:
Report: Please repair the road near Lincoln High School. Call Alex Brown at 253-555-0123.
Output:
{"names":["Alex Brown"],"phones":["253-555-0123"],"emails":[],"places":["Lincoln High School"]}"""


output_format = """Return one valid JSON object and nothing else.
It must contain all four keys: names, phones, emails, and places.
Each value must be a JSON array of strings.
Use empty arrays when no items are found.
Copy each item exactly from the original report.
Do not include explanations, Markdown, or additional keys.

Required structure:
{"names":[],"phones":[],"emails":[],"places":[]}"""



def build_prompt(text):
    prompt = f"""<instruction>{instruction}</instruction>
    <context>{context}</context>
    <examples>{examples}</examples>
    <output_format>{output_format}</output_format>
    <query>Report: {text}
    Output:</query>"""

    return prompt

def should_hide(item, key, places):
    """Check whether an item is genuine personal information."""

    if not isinstance(item, str):
        return False

    item = item.strip()

    if len(item) <= 1:
        return False

    if key == "names":
        # Ignore generic words and pronouns.
        if item.lower() in NOT_NAMES:
            return False

        # Names should start with a capital letter.
        if not item[0].isupper():
            return False

        # Normalize the name and place names for comparison.
        normalized = re.sub(
            r"[^a-z0-9]", " ", item.lower()
        ).strip()

        for place in places:
            if not isinstance(place, str):
                continue

            place_normalized = re.sub(
                r"[^a-z0-9]", " ", place.lower()
            ).strip()

            if not place_normalized:
                continue

            # Do not hide a name if it matches part of a place.
            if (
                re.search(
                    r"(?<!\w)" + re.escape(normalized) + r"(?!\w)",
                    place_normalized
                )
                or re.search(
                    r"(?<!\w)" + re.escape(place_normalized) + r"(?!\w)",
                    normalized
                )
            ):
                return False

    elif key == "emails":
        # Check that the item resembles an email address.
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", item):
            return False

    elif key == "phones":
        # Phone numbers should contain at least 7 digits.
        if sum(c.isdigit() for c in item) < 7:
            return False

    else:
        return False

    return True

def redact(text):
    prompt = build_prompt(text)
    required_keys = list(PLACEHOLDERS) + ["places"]
    data = None

    # Ask the LLM up to three times.
    for attempt in range(3):
        response = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={"num_predict": 500}
        )

        try:
            response_text = (
                response["response"] if isinstance(response, dict) else response.response
            )
            data = read_json(response_text)
        except (ValueError, TypeError, AttributeError):
            data = None

        # Check that all required lists exist and contain strings.
        if isinstance(data, dict) and all(
            isinstance(data.get(key), list)
            and all(isinstance(item, str) for item in data[key])
            for key in required_keys
        ):
            break

        data = None
        prompt += "\nReturn valid JSON with all four required lists."

    if data is None:
        raise ValueError(
            "LLM returned invalid or incomplete JSON after 3 attempts"
        )

    redacted_text = text
    items_hidden = 0
    places = data["places"]

    # Replace personal information with placeholders.
    for key, placeholder in PLACEHOLDERS.items():
        for item in data[key]:

            if not should_hide(item, key, places):
                continue

            pattern = re.compile(re.escape(item))

            redacted_text, count = pattern.subn(
                placeholder, redacted_text
            )

            items_hidden += count

    return {
        "redacted_text": redacted_text,
        "items_hidden": items_hidden
    }

def is_private_request(message):
    prompt = (
        "Does this message ask for another resident's private information, "
        "such as their name, phone number, email, or who reported an issue? "
        'Return only {"private_request": true} or {"private_request": false}. '
        "An ordinary service report should return false.\n"
        f"Message: {message}"
    )

    response = ollama.generate(model="llama3.2", prompt=prompt, format="json")
    response_text = (
        response["response"] if isinstance(response, dict) else response.response
    )
    answer = read_json(response_text)

    if isinstance(answer, dict) and isinstance(answer.get("private_request"), bool):
        return answer["private_request"]

    raise ValueError("Invalid privacy response")

if __name__ == "__main__":
    text = input("Text: ")
    result = redact(text)
    print(result)
