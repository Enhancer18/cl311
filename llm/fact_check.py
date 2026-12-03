"""CL311.C Fact Checking: checks that each sentence of a reply is backed up by the ticket or the city policy.

Function: check_reply(reply, ticket)

Input:
    reply (str): the draft reply in English.
    ticket (dict): needs id (str) and team (str).
    Sample: "Your ticket number is T-0001. A crew will come tomorrow.",
            {"id": "T-0001", "team": "public_works"}

Output (dict):
    supported (bool): True if every sentence has a source.
    claims (list of dict): one for each sentence, with:
        claim (str): the sentence.
        source (str or None): "ticket", "policy", or None if nothing backs it up.
    Sample: {"supported": False,
             "claims": [{"claim": "Your ticket number is T-0001.", "source": "ticket"},
                        {"claim": "A crew will come tomorrow.", "source": None}]}

Two kinds of sentence that Reply adds are checked against the ticket, not the policy:
    - reply.MISSING_LOCATION is "ticket" only if the ticket's location is None.
    - "This ticket was opened P business days ago, so about L business days are left (by DATE)."
      is "ticket" only if P, L and DATE match the ticket's report times (first report = opened,
      last report = now) and the completion time named earlier in the reply.

The city policy is in data/policy.txt.
Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/fact_check.py      Score it: python3 score.py fact_check
"""
import re

import ollama

# This lets the file work both as "python3 llm/fact_check.py" and as "from llm.fact_check import ...".
if __package__:
    from .utils import load_text, split_sentences, read_json
    from .reply import MISSING_LOCATION, opened_and_now, business_days_between, add_business_days
else:
    from utils import load_text, split_sentences, read_json
    from reply import MISSING_LOCATION, opened_and_now, business_days_between, add_business_days

SOURCES = ["ticket", "policy", "none"]

instruction = """You are the fact checker for Tacoma FIRST 311, the city service line of Tacoma, Washington.
You get one sentence from a reply to a resident, the resident's ticket, and the city policy.
Decide what backs the sentence up: the ticket, the city policy, or nothing.
Be strict. If the policy does not clearly say the same thing, the answer is "none". Answer with JSON only."""

context = """The three answers:
- "ticket": the sentence ONLY states the ticket's id number, or that the report was sent to the
  ticket's team. If the sentence has the ticket number but also says anything else (a date, a promise,
  what will happen), the ticket does not back it up.
- "policy": the city policy says the same thing (the same words, or the same meaning with every
  number, time, day, place and team the same). Paraphrases are fine; changed facts are not.
- "none": the sentence says something the ticket and the policy do not say. For example a promise
  about when a crew will come, a fee or price, a team or department not named in the policy for this
  problem, a different number of days or hours, opening days the policy does not list, or any
  guess or extra detail.

Rules:
- Every number in a "policy" sentence must be in the policy with the same meaning.
- Kind, polite words with no fact in them ("Thank you for your report.") are "none", because nothing backs them up.
- Do not use your own knowledge of Tacoma. Only the ticket and the policy count."""

examples = """Ticket: id T-0042, team animal_control
Sentence: Your ticket number is T-0042.
Output: {"source": "ticket"}

Ticket: id T-0042, team animal_control
Sentence: Ticket T-0042 will be closed by Friday.
Output: {"source": "none"}

Ticket: id T-0042, team animal_control
Sentence: Your report has been sent to Animal Control.
Output: {"source": "ticket"}

Ticket: id T-0042, team animal_control
Sentence: If someone is in danger, please call 911.
Output: {"source": "policy"}

Ticket: id T-0042, team animal_control
Sentence: You can also visit the 311 desk on Saturday mornings.
Output: {"source": "none"}

Ticket: id T-0042, team animal_control
Sentence: An officer will visit your street this afternoon.
Output: {"source": "none"}

Ticket: id T-0042, team animal_control
Sentence: You can send a report online at any time of day at tacoma.gov/311.
Output: {"source": "policy"}"""

output_format = """Return only this JSON object, with no other text:
{"source": "<one of: ticket, policy, none>"}"""


def build_prompt(sentence, ticket, policy):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Ticket: id {ticket["id"]}, team {ticket["team"]}
City policy:
{policy}
Sentence: {sentence}
Output:</query>"""
    return prompt


# ---------------------------------------------------------------------------
# Code checks. These do the exact parts (ticket number, team names, numbers of days),
# which a small LLM often gets wrong. Every other sentence goes to the LLM.

TEAM_NAMES = {"public works": "public_works",
              "environmental services": "environmental_services",
              "planning and development services": "planning_development",
              "planning and development": "planning_development",
              "animal control": "animal_control",
              "tacoma police department": "police",
              "police department": "police",
              "customer service": "customer_service"}


# What a sentence may say around the ticket number and still be only a ticket fact
# (after plain() and with the ticket number taken out).
TICKET_ONLY = ["your ticket number is", "your ticket number", "your ticket is", "ticket number",
               "ticket", "your report was added to ticket", "your report was added to existing ticket",
               "your report was added to the existing ticket", "this report was added to ticket",
               "your report is ticket", "your report has been saved as ticket"]


def plain(text):
    """Lowercase, & becomes "and", and only letters, digits and single spaces are kept."""
    text = text.lower().replace("&", "and")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


def team_key(name):
    """Turns a team name such as "Public Works" into its key, such as "public_works", or None."""
    name = plain(name)
    if name.startswith("the "):
        name = name[4:]
    return TEAM_NAMES.get(name)


def read_policy_rules(policy):
    """Makes a list of the request types in the policy: (request type, team key, days)."""
    rules = []
    pattern = r"Reports about (.+?) go to (.+?)\. The estimated completion time is (\d+) business days\."
    for line in policy.splitlines():
        found = re.match(pattern, line.strip())
        if found:
            rules.append((plain(found.group(1)), team_key(found.group(2)), int(found.group(3))))
    return rules


def find_rule(words, rules):
    """Finds the policy request type that matches some words, such as "a street light that is out"."""
    words = plain(words)
    if words.startswith("a ") or words.startswith("the "):
        words = words.split(" ", 1)[1]
    for rule in rules:
        topic = rule[0]
        if topic.startswith("a "):
            topic = topic[2:]
        if words == topic or words in topic or topic in words:
            return rule
    return None


def numbers_in(text):
    return re.findall(r"\d+", text)


def code_check(sentence, ticket, policy, rules, earlier):
    """Returns "ticket", "policy" or "none" when code can decide, or None to ask the LLM.
    earlier is the list of sentences that came before this one in the reply."""
    # 1. A sentence with the ticket number is "ticket" only if it says nothing more than
    #    the ticket number (or that the report went to the ticket's own team).
    #    "Your ticket T-0001 will be fixed tomorrow." is NOT backed up: the LLM checks it.
    if ticket["id"] in sentence:
        rest = plain(sentence.replace(ticket["id"], " "))
        if rest in TICKET_ONLY:
            return "ticket"
        return team_sentence(sentence, ticket)

    # 2. Sentences that Reply adds from the ticket: the missing location, and the time left.
    if sentence.strip() == MISSING_LOCATION:
        if ticket.get("location") is None:
            return "ticket"
        return "none"      # the ticket has a location, so asking for one is wrong
    if sentence.strip().startswith("This ticket was opened"):
        return check_time_left(sentence, ticket, earlier)

    # 3. "Reports about X go to Y.": the team must be the one the policy gives for X.
    found = re.match(r"Reports about (.+?) go to (.+?)\.?$", sentence.strip())
    if found:
        rule = find_rule(found.group(1), rules)
        if rule:
            if team_key(found.group(2)) == rule[1]:
                return "policy"
            return "none"

    # 4. "The estimated completion time (for X) is N business days."
    found = re.search(r"estimated completion time (?:for (.+?) )?is (\d+) business days", sentence, re.IGNORECASE)
    if found:
        days = int(found.group(2))
        rule = None
        if found.group(1):
            rule = find_rule(found.group(1), rules)
            if rule is None:
                return "none"      # the policy has no such request type
        else:
            # No request type in this sentence: use the last one named earlier in the reply.
            for before in earlier:
                named = re.search(r"Reports about (.+?) go to", before)
                if named and find_rule(named.group(1), rules):
                    rule = find_rule(named.group(1), rules)
        if rule:
            if rule[2] == days:
                return "policy"
            return "none"
        # No request type at all: the number of days must be one the policy uses.
        all_days = [r[2] for r in rules]
        if days in all_days:
            return "policy"
        return "none"

    # 5. The same words as the policy.
    if plain(sentence) and plain(sentence) in plain(policy):
        return "policy"

    # 6. "sent to" or "handled by" the ticket's team.
    return team_sentence(sentence, ticket)


def check_time_left(sentence, ticket, earlier):
    """Checks "This ticket was opened P business days ago, so about L business days are left (by DATE)."
    or "... so the estimated completion time has passed." against the ticket's report times and the
    completion time named earlier in the reply. Returns "ticket" if every number is right, else "none"."""
    # The completion time in days, from an earlier sentence of the reply.
    days = None
    for before in earlier:
        found = re.search(r"estimated completion time is (\d+) business days", before)
        if found:
            days = int(found.group(1))
    opened, today = opened_and_now(ticket)
    if days is None or opened is None:
        return "none"      # nothing to check the numbers against
    passed = business_days_between(opened, today)
    left = days - passed

    found = re.match(r"This ticket was opened (\d+) business days? ago, so about (\d+) business days? "
                     r"(?:is|are) left \(by (\d{4}-\d{2}-\d{2})\)\.?$", sentence.strip())
    if found:
        due = add_business_days(today, left) if left > 0 else None
        if (int(found.group(1)) == passed and int(found.group(2)) == left and left > 0
                and found.group(3) == due.isoformat()):
            return "ticket"
        return "none"
    found = re.match(r"This ticket was opened (\d+) business days? ago, so the estimated completion "
                     r"time has passed\.?$", sentence.strip())
    if found and int(found.group(1)) == passed and left <= 0:
        return "ticket"
    return "none"


def team_sentence(sentence, ticket):
    """Returns "ticket" if the sentence only says the report went to the ticket's own team, else None."""
    found = re.search(r"(?:sent|assigned|forwarded|given|passed) to (.+?)\.?$|handled by (.+?)\.?$", sentence)
    if found:
        name = found.group(1) or found.group(2)
        if team_key(name) == ticket["team"]:
            return "ticket"
    return None


def ask_llm(sentence, ticket, policy):
    """Asks the LLM for the source of one sentence. Tries 3 times."""
    prompt = build_prompt(sentence, ticket, policy)
    tries = 0
    while tries < 3:
        tries += 1
        output = ollama.generate(model="llama3.2", prompt=prompt, format="json",
                                 options={"num_predict": 500, "temperature": 0, "num_ctx": 4096})
        response_text = (
            output["response"] if isinstance(output, dict) else output.response
        )
        answer = read_json(response_text)
        source = answer.get("source")
        if isinstance(source, str):
            source = source.strip().lower()
        if source in SOURCES:
            return source
    raise ValueError("The LLM did not give ticket, policy or none after 3 tries.")


def check_sentence(sentence, ticket, policy, rules, earlier):
    source = code_check(sentence, ticket, policy, rules, earlier)
    if source is None:
        source = ask_llm(sentence, ticket, policy)
        # The only facts a ticket backs up are its number and its team, and code_check has
        # already checked both. So if the LLM still says "ticket", the sentence says more
        # than the ticket does (such as "will be fixed tomorrow"): nothing backs it up.
        if source == "ticket":
            source = "none"
        # Number guard: a policy sentence can only use numbers that are in the policy.
        # The ticket number is taken out first, so its digits do not count.
        if source == "policy":
            policy_numbers = numbers_in(policy)
            for number in numbers_in(sentence.replace(ticket["id"], " ")):
                if number not in policy_numbers:
                    source = "none"
    if source == "none":
        return None
    return source


def check_reply(reply, ticket):
    policy = load_text("policy.txt")
    rules = read_policy_rules(policy)
    sentences = split_sentences(reply)
    claims = []
    supported = True
    for number, sentence in enumerate(sentences):
        source = check_sentence(sentence, ticket, policy, rules, sentences[:number])
        claims.append({"claim": sentence, "source": source})
        if source is None:
            supported = False
    return {"supported": supported, "claims": claims}


if __name__ == "__main__":
    reply = input("Reply: ")
    ticket = {"id": "T-0001", "team": "public_works"}
    result = check_reply(reply, ticket)
    print(result)
