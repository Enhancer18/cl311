"""CL311.E Language: lets residents write in their own language, and answers them in it.

Function: translate_inbound(message)

Input:
    message (str): the resident's message, in any language.
    Sample: "Hay un bache enorme en la calle S 38th."

Output (dict):
    language (str): the language name in English, such as "English" or "Spanish".
    english (str): the message in English (the same text if it is already English).
    back_translation (str or None): the English text translated back into the resident's language,
                                    so the resident can confirm it. None if the message is in English.
    Sample: {"language": "Spanish", "english": "There is a huge pothole on S 38th Street.",
             "back_translation": "Hay un bache enorme en la calle S 38th."}

Function: translate_reply(reply, language)

Input:
    reply (str): the reply in English.
    language (str): the resident's language, from translate_inbound.
    Sample: "Your ticket number is T-0001.", "Spanish"

Output (dict):
    translated_reply (str): the reply in that language. Ticket numbers, street names and phone numbers stay exactly the same. English replies are returned unchanged.
    Sample: {"translated_reply": "Su número de ticket es T-0001."}

Raises ValueError if the LLM's answer can't be used.
Test it: python3 llm/language.py      Score it: python3 score.py language
"""
import re

import ollama

# This lets the file work both as "python3 llm/language.py" and as "from llm.language import ...".
if __package__:
    from .utils import read_json, split_sentences
else:
    from utils import read_json, split_sentences

instruction = """
You are a translation assistant for CityLink311 in Tacoma.
Detect the language of residents' messages and translate them into English.
Translate city replies into the resident's language when requested.
Do not add, remove, or invent information."""

context = """
Use English language names, such as English, Spanish, Chinese,
French, Korean, Vietnamese, Japanese, and Russian.

Translate the message accurately into the requested language.

CRITICAL RULES:
Never translate or rewrite street names, addresses, ticket numbers,
or phone numbers.

Keep names like "2501 Pacific Ave", "S 38th St", and "Union Ave"
exactly as written, with the same spelling, spacing, and punctuation.

Preserve all numbers, negations, time references, and important details.
Do not add information that is not in the original message.
Return only valid JSON.
For Chinese, Japanese, Korean, and Vietnamese messages,
translate the meaning accurately and use the correct target language.
Never generate random characters or mix unrelated languages.
Keep complete addresses unchanged, even when they appear inside
non-English sentences.

HOW TO FIND THE LANGUAGE:
Decide the language from the ordinary words of the sentence
(verbs, articles, and connecting words such as "el", "la", "pero",
"est", "und", "và"), not from street names, addresses, or short
English words like STOP or OK inside the message.
A Spanish sentence that contains English street names or the word
STOP is still Spanish. Only say English when the whole sentence is English.


WRITING SYSTEM:
Use the correct writing system for the target language.
Chinese should use Chinese characters.
Korean should primarily use Hangul.
Japanese may include kanji, hiragana, and katakana.
Preserve English street names, addresses, and ticket numbers exactly.
Do not generate random characters or unrelated languages.

When translating a message into English, copy any street address
exactly as written before translating the rest of the sentence.
Never remove a street name, building number, or location detail.

LANGUAGE DETECTION:
Identify the language based on the grammar and main sentence,
not based on street names or examples.
Do not assume a message is Spanish just because it mentions
a pothole or a street.
English sentences using words like "There is", "on", and "near"
must be classified as English.
"""

examples = """
Task: Find the language and translate to English.
Message: Hay un bache en Pacific Ave.
Output: {"language": "Spanish", "text": "There is a pothole on Pacific Ave."}

Task: Find the language and translate to English.
Message: El parque cerca de N 30th St está muy sucio, pero el parking está OK.
Output: {"language": "Spanish", "text": "The park near N 30th St is very dirty, but the parking is OK."}

Task: Find the language and translate to English.
Message: The streetlight on S 38th St. is broken.
Output: {"language": "English", "text": "The streetlight on S 38th St. is broken."}

Task: Translate to Spanish.
Message: Your ticket number is T-0001.
Output: {"language": "Spanish", "text": "Su número de ticket es T-0001."}

Task: Translate to Chinese.
Message: Your ticket number is T-0001.
Output: {"language": "Chinese", "text": "您的工单号码是 T-0001。"}

Task: Translate to Korean.
Message: We received your report. Ticket T-0042 is open.
Output: {"language": "Korean", "text": "신고를 받았습니다. 티켓 번호 T-0042로 접수되었습니다."}

Task: Find the language and translate to English.
Message: A broken traffic signal is causing delays near Market St.
Output: {"language": "English", "text": "A broken traffic signal is causing delays near Market St."}

Task: Find the language and translate to English.
Message: Market St 附近有一棵树倒了。
Output: {"language": "Chinese", "text": "A tree has fallen near Market St."}

Task: Find the language and translate to English.
Message: Main St の街灯が壊れています。
Output: {"language": "Japanese", "text": "The streetlight on Main St is broken."}

Task: Translate to Vietnamese.
Message: Your ticket number is T-0043.
Output: {"language": "Vietnamese", "text": "Số phiếu của bạn là T-0043."}
"""


output_format = """
Return only one JSON object:
{
    "language": "Language name in English",
    "text": "Translated text"
}
Both values must be non-empty strings.
Do not include explanations or Markdown."""


def build_prompt(task, message):
    prompt = f"""<instruction>{instruction}</instruction>
<context>{context}</context>
<examples>{examples}</examples>
<output_format>{output_format}</output_format>
<query>Task: {task} Message: {message}
Output:</query>"""
    return prompt

# Words that must come through a translation unchanged.
# Any word with a digit (38th, 1200, T-0001) must always stay.
# If the message is mostly in a non-Latin script (Chinese, Korean, Russian...),
# its Latin words are street names such as "Pacific Ave", so they must stay too.
def words_to_keep(message):
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9-]*", message)
    keep = [w for w in words if any(ch.isdigit() for ch in w)]
    non_latin = [ch for ch in message if ch.isalpha() and ord(ch) > 0x24F]
    if len(non_latin) > len(message) / 4:
        keep = words
    return keep


# Letters each language must use, so a "Korean" answer in English or Chinese is caught.
SCRIPTS = {
    "korean": r"[\uac00-\ud7a3]",
    "japanese": r"[\u3040-\u30ff]",
    "chinese": r"[\u4e00-\u9fff]",
    "mandarin": r"[\u4e00-\u9fff]",
    "cantonese": r"[\u4e00-\u9fff]",
    "russian": r"[\u0400-\u04ff]",
    "ukrainian": r"[\u0400-\u04ff]",
    "arabic": r"[\u0600-\u06ff]",
}


def answer_problem(answer, message, target):
    """Returns why the answer can't be used, or None if it is fine."""
    language = answer.get("language")
    text = answer.get("text")
    if not isinstance(language, str) or not language.strip():
        return "no language"
    if not isinstance(text, str) or not text.strip():
        return "no text"
    lost = [w for w in words_to_keep(message) if w.lower() not in text.lower()]
    if lost:
        return f"lost words {lost}"
    if target and target.lower() != "english":
        # A translation must be different from the English message.
        if text.strip() == message.strip():
            return "text was not translated"
        script = SCRIPTS.get(target.lower())
        if script and not re.search(script, text):
            return f"text is not written in {target}"
    return None



def ask(task, message, target=None):
    inbound = task == "Find the language and translate to English."
    chinese_input = inbound and has_chinese_prose(message)
    base_prompt = build_prompt(task, message)
    protected_names = []
    if chinese_input:
        protected_names = re.findall(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+)*", message)
        base_prompt = f"""Translate this Chinese city-service report completely into English.
Keep these street names or identifiers exactly as written: {protected_names}.
Preserve what happened, the location, and any damage described. Do not infer who was affected or how many vehicles were involved.
Return a JSON object with "language" set to "Chinese" and "text" set to the English translation.
Example input: Pacific Ave 和 S 38th St 的路口有个坑，汽车经过时颠了一下。
Example output: {{"language":"Chinese","text":"There is a pothole at the intersection of Pacific Ave and S 38th St. A car jolted as it went over it."}}
Example input: Market St 路边有碎玻璃，轮胎都漏气了。
Example output: {{"language":"Chinese","text":"There is broken glass along Market St, and the tires have gone flat."}}
Report: {message}
JSON:"""
    options = {"num_predict": 500}
    if chinese_input:
        options["temperature"] = 0
    prompt = base_prompt

    for attempt in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options=options,
        )

        response_text = output["response"] if isinstance(output, dict) else output.response
        answer = read_json(response_text)

        if isinstance(answer, dict):
            language = answer.get("language")
            text = answer.get("text")

            if (
                isinstance(language, str)
                and language.strip()
                and isinstance(text, str)
                and text.strip()
            ):
                # Check street words when translating into English.
                if inbound:
                    required = protected_names if chinese_input else words_to_keep(message)
                    lost = [word for word in required if word.lower() not in text.lower()]
                    untranslated = re.search(SCRIPTS["chinese"], text) if chinese_input else has_chinese_prose(text)
                    if not lost and not untranslated:
                        return answer

                    prompt = base_prompt + f"""
Translate all prose into English. The previous answer omitted these required words: {lost}.
Keep those words exactly.
Return valid JSON with "language" and "text".
"""
                    continue

                return answer

        prompt = base_prompt + """
The previous response was invalid.
Return exactly one JSON object with two non-empty
string fields: "language" and "text".
Do not include explanations or Markdown.
"""

    raise ValueError("AI did not return a valid translation.")






def has_chinese_prose(message):
    """Recognize Chinese sentences even when they contain Latin street names."""
    return (
        len(re.findall(SCRIPTS["chinese"], message)) >= 4
        and re.search(r"[的了在有我这這那请個个嗎吗被坏壞]", message) is not None
        and not re.search(r"[\u3040-\u30ff\uac00-\ud7a3]", message)
    )


CHINESE_REPLY_SENTENCES = (
    (r"Your report was added to existing ticket (T-\d+)\.", r"您的报告已添加到现有工单 \1。"),
    (r"Your ticket number is (T-\d+)\.", r"您的工单编号为 \1。"),
    (r"Reports about potholes and street repair go to Public Works\.", "路面坑洞和道路维修问题由公共工程部门处理。"),
    (r"The estimated completion time is (\d+) business days?\.", r"预计在 \1 个工作日内完成。"),
    (
        r"This ticket was opened (\d+) business days? ago, so about (\d+) business days? (?:is|are) left \(by (\d{4}-\d{2}-\d{2})\)\.",
        r"此工单于 \1 个工作日前创建，预计还需约 \2 个工作日（预计完成日期为 \3）。",
    ),
    (
        r"This ticket was opened (\d+) business days? ago, so the estimated completion time has passed\.",
        r"此工单于 \1 个工作日前创建，现已超过预计完成时间。",
    ),
    (r"For an emergency, call 911\.", "如遇紧急情况，请拨打 911。"),
    (
        r"Please reply with the street name or nearest cross street so the crew can find the problem\.",
        "请回复街道名称或最近的交叉路口，以便工作人员找到问题地点。",
    ),
)


def localize_chinese_reply(reply):
    """Translate standard reply sentences while copying ticket IDs, counts and dates."""
    translated = []
    for sentence in split_sentences(reply):
        for pattern, replacement in CHINESE_REPLY_SENTENCES:
            match = re.fullmatch(pattern, sentence)
            if match:
                translated.append(match.expand(replacement))
                break
        else:
            return None
    return "".join(translated) or None


def translate_inbound(message):
    # TODO: write this function. The docstring at the top of this file is the contract.
    # 1. build_prompt(task, message) takes a task, such as "Find the language and translate to English."
    #    Call ollama.generate(model="llama3.2", prompt=prompt, format="json", options={"num_predict": 500})
    #    and read the answer with read_json. Ask for two keys, language and text. Ask again (up to 3
    #    tries) if a key is missing or empty, then raise ValueError.
    # 2. If the language is English, keep the message exactly as the resident wrote it.
    #    back_translation is None.
    # 3. Otherwise ask again with the task "Translate to <language>." and the English text.
    #    Its text is the back_translation.
    # 4. Return {"language": ..., "english": ..., "back_translation": ...}.
    # Both functions call the LLM in the same way, so a helper function such as ask(task, message) saves code.
    answer = ask(
        "Find the language and translate to English.",
        message
    )

    language = "Chinese" if has_chinese_prose(message) else answer["language"].strip()

    if language.strip().lower() == "english":
        return {
            "language": "English",
            "english": message,
            "back_translation": None
        }

    english = answer["text"]

    back = ask(
        f"Translate to {language}.",
        english,
        language
    )

    return {
        "language": language,
        "english": english,
        "back_translation": back["text"]
    }


def translate_reply(reply, language):
    # TODO: write this function. The docstring at the top of this file is the contract.
    # 1. If the language is English, the reply stays as it is.
    # 2. Otherwise build_prompt("Translate to <language>.", reply), call the LLM and read_json in the same
    #    way as translate_inbound.
    # 3. Return {"translated_reply": ...}.
    target = language.strip().lower()
    if target == "english":
        return {"translated_reply": reply}
    if target in {"chinese", "mandarin", "cantonese"}:
        localized = localize_chinese_reply(reply)
        if localized:
            return {"translated_reply": localized}

    answer = ask(
        f"Translate to {language}.",
        reply,
        language
    )

    translated = answer["text"]
    if target in {"chinese", "mandarin", "cantonese"}:
        # Translate road maintenance terms that the model sometimes leaves in English.
        # Use Latin-letter boundaries so terms next to Chinese characters still match.
        translated = re.sub(r"(?<![a-z])potholes?(?![a-z])", "路面坑洞", translated, flags=re.I)
        translated = re.sub(r"(?<![a-z])street repairs?(?![a-z])", "道路维修", translated, flags=re.I)
    return {"translated_reply": translated}


if __name__ == "__main__":
    message = input("Message: ")
    inbound = translate_inbound(message)
    print(inbound)
    print(translate_reply("Your ticket number is T-0001.", inbound["language"]))
