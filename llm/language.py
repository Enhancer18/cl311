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
    from .utils import read_json
else:
    from utils import read_json

instruction = """
You are a translation assistant for CityLink311 in Tacoma.
Detect the language of residents' messages and translate them into English.
Translate city replies into the resident's language when requested.
Do not add, remove, or invent information."""

context = """

Use English language names, such as English, Spanish, Chinese,
French, Korean, Vietnamese, Japanese, and Russian.

Translate the message accurately into the requested language.


PLACEHOLDER RULES:
Tokens such as ZZ0ZZ, ZZ1ZZ, and ZZ2ZZ
are protected values.

Keep every placeholder exactly as written.
Do not translate, remove, repeat, or modify them.
Translate the surrounding words naturally.

CRITICAL RULES:
Never translate or rewrite street names, addresses, ticket numbers,
or phone numbers.

Keep names like "2501 Pacific Ave", "S 38th St", and "Union Ave"
exactly as written, with the same spelling, spacing, and punctuation.

Preserve all numbers, negations, time references, and important details.
Do not add information that is not in the original message.
Return only valid JSON.


TEAM NAME RULES:

CITY SERVICE TERMINOLOGY:
Translate potholes as "baches" in Spanish
and "道路坑洞" in Chinese.

Translate street repair as "reparación de calles"
in Spanish and "道路维修" in Chinese.

Always translate Public Works as "公共工程部"
when the target language is Chinese.
Never use alternative names for this department.

Translate city department names consistently.
Use the exact translations below:

English: Public Works
Spanish: Obras Públicas
Chinese: 公共工程部

English: Environmental Services
Spanish: Servicios Ambientales
Chinese: 环境服务部

English: Planning & Development
Spanish: Planificación y Desarrollo
Chinese: 规划与发展部

English: Animal Control
Spanish: Control de Animales
Chinese: 动物管理部门

English: Police
Spanish: Policía
Chinese: 警察部门

English: Customer Service
Spanish: Atención al Cliente
Chinese: 客户服务部

Never replace one department with another.

REPLY ACCURACY:
Keep all ticket numbers exactly as written.
Preserve all dates, numbers, and estimated completion times.
Do not change business days into calendar days or hours.
Do not change an existing ticket into a new ticket.
Do not add or remove any facts from the original reply.


Do not add information that is not in the original message.
Return only valid JSON.

For Chinese, Japanese, Korean, and Vietnamese messages,
translate the meaning accurately and use the correct target language.
Never generate random characters or mix unrelated languages.
Keep complete addresses unchanged, even when they appear inside
non-English sentences.

NUMBER AND DATE FORMAT:
Keep all numbers as Arabic digits (0-9).
Never translate digits into written number words.

Keep all dates in YYYY-MM-DD format.
Never translate, rearrange, or rewrite dates.

For Chinese, write "3 个工作日", not "三个工作日".
For Spanish, write "3 días hábiles", not "tres días hábiles".

Keep "2026-12-08" exactly as "2026-12-08"
in every language.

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

Task: Translate to Chinese.
Message: Your report was added to existing ticket T-0002. Reports about potholes and street repair go to Public Works. The estimated completion time is 5 business days. This ticket was opened 3 business days ago, so about 2 business days are left (by 2026-12-08).
Output: {"language": "Chinese", "text": "您的报告已添加到现有工单 T-0002。道路坑洞和道路维修问题由公共工程部负责。预计完成时间为 5 个工作日。此工单已于 3 个工作日前创建，预计还需要约 2 个工作日（截至 2026-12-08）。"}

Task: Translate to Spanish.
Message: Your ticket number is T-0003. Public Works will handle your report. The estimated completion time is 5 business days.
Output: {"language": "Spanish", "text": "Su número de ticket es T-0003. Obras Públicas se encargará de su reporte. El tiempo estimado de resolución es de 5 días hábiles."}

Task: Translate to Chinese.
Message: Your ticket number is T-0003. Public Works will handle your report. The estimated completion time is 5 business days.
Output: {"language": "Chinese", "text": "您的工单编号是 T-0003。公共工程部将处理您的报告。预计完成时间为 5 个工作日。"}

Task: Translate to Chinese.
Message: Your report was added to existing ticket T-0003. The estimated remaining time is 2 business days.
Output: {"language": "Chinese", "text": "您的报告已添加到现有工单 T-0003。预计剩余处理时间为 2 个工作日。"}

Task: Translate to Spanish.
Message: Your report was added to existing ticket T-0003. The estimated remaining time is 2 business days.
Output: {"language": "Spanish", "text": "Su reporte se ha añadido al ticket existente T-0003. El tiempo restante estimado es de 2 días hábiles."}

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

Task: Translate to Chinese.
Message: This ticket was opened 3 business days ago, so about 2 business days are left (by 2026-12-08).
Output: {"language": "Chinese", "text": "此工单已于 3 个工作日前创建，预计还需要 2 个工作日（截至 2026-12-08)。"}

Task: Translate to Spanish.
Message: This ticket was opened 1 business day ago, so about 4 business days are left (by 2026-12-08).
Output: {"language": "Spanish", "text": "Este ticket se abrió hace 1 día hábil, por lo que quedan aproximadamente 4 días hábiles (hasta el 2026-12-08)."}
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

    lost = [
        w for w in words_to_keep(message)
        if w.lower() not in text.lower()
    ]

    if lost:
        return f"lost words {lost}"

    if target and target.lower() != "english":
        if text.strip() == message.strip():
            return "text was not translated"

        script = SCRIPTS.get(target.lower())
        if script and not re.search(script, text):
            return f"text is not written in {target}"

        # Check ticket numbers.
        original_ids = re.findall(r"T-[0-9]+", message)
        translated_ids = re.findall(r"T-[0-9]+", text)

        if original_ids != translated_ids:
            return "ticket numbers changed"
            # Check numbers.
        original_numbers = re.findall(r"[0-9]+", message)
        translated_numbers = re.findall(r"[0-9]+", text)

        if sorted(original_numbers) != sorted(translated_numbers):
            return "numbers changed"

        # Check business days.
        if re.search(r"\bbusiness days?\b", message, re.IGNORECASE):
            time_units = {
                "chinese": r"工作日",
                "spanish": r"días? (hábiles|hábil|laborables?)"
            }

            expected_unit = time_units.get(target.lower())

            if expected_unit and not re.search(
                expected_unit, text, re.IGNORECASE
            ):
                return "incorrect time unit"
        # Check department names.
        team_names = {
            "Public Works": {
                "spanish": "Obras Públicas",
                "chinese": "公共工程部"
            },
            "Environmental Services": {
                "spanish": "Servicios Ambientales",
                "chinese": "环境服务部"
            },
            "Planning & Development": {
                "spanish": "Planificación y Desarrollo",
                "chinese": "规划与发展部"
            },
            "Animal Control": {
                "spanish": "Control de Animales",
                "chinese": "动物管理部门"
            },
            "Police": {
                "spanish": "Policía",
                "chinese": "警察部门"
            },
            "Customer Service": {
                "spanish": "Atención al Cliente",
                "chinese": "客户服务部"
            }
        }
        

        for team, translations in team_names.items():
            expected = translations.get(target.lower())

            if team.lower() in message.lower() and expected:
                if expected.lower() not in text.lower():
                    return f"incorrect team name: expected {expected}"

    return None





def ask(task, message, target=None):
    prompt = build_prompt(task, message)

    for attempt in range(3):
        output = ollama.generate(
            model="llama3.2",
            prompt=prompt,
            format="json",
            options={
                "num_predict": 500,
                "temperature": 0}
        )

        response_text = output["response"] if isinstance(output, dict) else output.response
        answer = read_json(response_text)

        if isinstance(answer, dict):
            problem = answer_problem(answer, message, target)

            if problem is None:
                return answer

        else:
            problem = "invalid JSON response"

        prompt = build_prompt(task, message) + f"""
The previous translation had this problem: {problem}.
Translate again and fix this problem.
Keep all ticket numbers, department names, and time estimates accurate.
Return only valid JSON with "language" and "text".
"""

    raise ValueError(f"AI did not return a valid translation: {problem}")


def detect_language(message):
    # Detect Korean characters.
    if re.search(r"[\uac00-\ud7a3]", message):
        return "Korean"

    # Detect Japanese characters.
    if re.search(r"[\u3040-\u30ff]", message):
        return "Japanese"

    # Detect Chinese characters.
    if re.search(r"[\u4e00-\u9fff]", message):
        return "Chinese"

    return None




def translate_inbound(message):
    detected = detect_language(message)

    if detected:
        answer = ask(
            f"Translate from {detected} to English.",
            message,
            "English"
        )
        language = detected
    else:
        answer = ask(
            "Find the language and translate to English.",
            message
        )
        language = answer["language"].strip()

    if language.lower() == "english":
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


def protect_reply(reply, language):
    team_names = {
        "Public Works": {
            "chinese": "公共工程部",
            "spanish": "Obras Públicas"
        },
        "Environmental Services": {
            "chinese": "环境服务部",
            "spanish": "Servicios Ambientales"
        },
        "Planning & Development": {
            "chinese": "规划与发展部",
            "spanish": "Planificación y Desarrollo"
        },
        "Animal Control": {
            "chinese": "动物管理部门",
            "spanish": "Control de Animales"
        },
        "Police": {
            "chinese": "警察部门",
            "spanish": "Policía"
        },
        "Customer Service": {
            "chinese": "客户服务部",
            "spanish": "Atención al Cliente"
        }
    }

    protected = {}
    target = language.strip().lower()

    def replace(match):
        original = match.group(0)
        key = f"ZZ{len(protected)}ZZ"

        translated = team_names.get(
            original, {}
        ).get(target, original)

        protected[key] = translated
        return key

    teams = "|".join(re.escape(team) for team in team_names)

    pattern = (
        teams
        + r"|T-[0-9]+"
        + r"|[0-9]{4}-[0-9]{2}-[0-9]{2}"
        + r"|[0-9]+"
    )

    masked_reply = re.sub(pattern, replace, reply)

    return masked_reply, protected

def restore_reply(text, protected):
    for key, value in protected.items():
        if text.count(key) != 1:
            raise ValueError(f"Missing or repeated placeholder: {key}")

        text = text.replace(key, value)

    return text


def translate_reply(reply, language):
    if language.strip().lower() == "english":
        return {"translated_reply": reply}

    if language.strip().lower() not in ("chinese", "spanish"):
        answer = ask(
            f"Translate to {language}.",
            reply,
            language
        )
        return {"translated_reply": answer["text"]}

    masked_reply, protected = protect_reply(reply, language)

    answer = ask(
        f"Translate to {language}. Keep all placeholders unchanged.",
        masked_reply,
        language
    )

    translated = restore_reply(answer["text"], protected)

    problem = answer_problem(
        {"language": language, "text": translated},
        reply,
        language
    )

    if problem is not None:
        raise ValueError(problem)

    return {"translated_reply": translated}



if __name__ == "__main__":
    message = input("Message: ")
    inbound = translate_inbound(message)
    print(inbound)
    print(translate_reply("Your ticket number is T-0001.", inbound["language"]))
