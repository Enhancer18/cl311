# CityLink 311

CityLink 311 is an AI assistant for **Tacoma FIRST 311**, the city's service line for non-emergency problems like potholes, broken street lights, dumped trash or loose animals.

Residents describe a problem **in their own words and in any language**. The assistant asks for anything the crew still needs, shows the report back for the resident to check, and only files it once they confirm. It sends the report to the right city team, keeps **one ticket per problem** even when many people report it, and tells the resident what happens next using only facts from the city's policy. City staff sign in to see every ticket and move it from **Open → Assigned → In Progress → Closed**, and residents can follow that progress.

Every LLM call runs on your own computer with **llama3.2** through [Ollama](https://ollama.com). No data leaves the machine.

[![Watch the CityLink 311 demo video](docs/thumbnail.png)](https://youtu.be/ZEPrcqZsdxM)

*Click the picture to watch the demo (under 5 minutes).*

> CityLink 311 is a student prototype for TECHIN 509 at the University of Washington. It is not an official City of Tacoma service. In an emergency, call 911.

---

## What it can do

**For residents** (website or terminal, no account needed, just a phone number)
- **Chat to report a problem in any language.** English, Spanish, Chinese, Vietnamese and more: the assistant answers in the resident's language.
- **Asked for what's missing.** If the message doesn't say where the problem is, the assistant asks. It also asks for optional contact details and anything else the crew should know.
- **Review before sending.** A review card shows the problem, the place, the time and what the crew needs to do. The resident can **Confirm and send**, **Edit** or **Cancel**. Nothing is saved before Confirm.
- **A ticket number and what happens next.** The reply names the team and gives the city's estimated completion time, taken word for word from the policy in `data/policy.txt`.
- **One ticket per problem.** If someone else already reported the same problem (different words, different language, days apart), the report joins that ticket and the reply says so.
- **My reports.** Residents see their own tickets with a status tracker and the notes city staff have left.
- **Safe answers to unusual messages.** Questions that aren't city problems ("What's the weather this weekend?") get a polite reply that 311 can't help with that. Requests for other people's details ("Who reported me?") are politely refused. Urgent problems also get "For an emergency, call 911."

**For city staff** (website, sign-in required)
- **Every ticket in one place:** counts by status, filters by team and status, and the urgency of each ticket.
- **Ticket details:** every report on the ticket, with its time, sender, original message, the reply that was sent and any contact details the resident chose to give.
- **Status updates:** move a ticket one step with a single click, or pick any stage and add a progress note. Each update is time-stamped in the ticket's history and shown to the resident.
- **Test tools:** run a whole file of messages through the assistant, or delete all tickets to start a fresh demo.

**Message files** (the original batch mode)
- Send a JSON file of text messages through the assistant, one reply per message, with no typing. This is how a list of incoming 311 texts is processed in one go.

---

## Quick start

You need **Python 3.10+** and the **Ollama** app.

```bash
git clone https://github.com/Enhancer18/cl311.git
cd cl311
git checkout Phase-3
python -m pip install -r requirements.txt
```

Open the Ollama app and download the model once:
```bash
ollama pull llama3.2
```
(If the `ollama` command isn't found, use `python -c "import ollama; ollama.pull('llama3.2')"`.)
On Windows, if `python` opens the Microsoft Store, type `py` instead.

To start with no tickets, set `data/tickets.json` to `[]`.

### Three ways to use it

| Mode | Command | Best for |
|---|---|---|
| **Website** (residents and staff) | `python -m streamlit run app.py` | Trying everything; the demo video |
| **Chatbot in the terminal** (`main_phase3`) | `python main.py phase3` (or just `python main.py`) | The conversation without a browser |
| **Message file** (`main_phase2`) | `python main.py phase2 data/test_messages.json` | Processing a batch of texts, one reply each |

---

## Using the website

```bash
python -m streamlit run app.py
```
It opens at **http://localhost:8501**. If Streamlit asks for an email the first time, just press Enter.

![The start page](docs/start-page.png)

### As a resident
1. Click **Report or track a problem** and type your phone number (at least 10 digits). It connects your reports, and only staff can see it.
2. Describe the problem in the chat, or click an example such as **💡 Street light out**.
3. Answer the follow-up questions. The tracker at the top shows the steps: Describe → Where → Contact → Details → Review. For contact details, type an email or phone number, or `skip`.
4. Check the review card, then click **Confirm and send**, **Edit** or **Cancel**.
5. You get your ticket number and the city's estimate. Open **My reports** to follow its status.

Things to try:
- `Hay un bache enorme en mi calle.` → the assistant asks, in Spanish, where it is.
- `What's the weather this weekend?` → a polite "we can only help with city services" reply.
- `A huge sinkhole opened on Pearl St, a car almost fell in` → "For an emergency, call 911." first.

### As city staff
1. Go back to the **Start page** and click **Staff sign in**.
2. Sign in with **username `staff`** and **password `cl311demo`**. These are demo credentials for local testing. To set your own: `CL311_STAFF_USER` and `CL311_STAFF_PASSWORD` environment variables before starting.
3. **Tickets:** pick a ticket under **Open a ticket**. Click **Move to Assigned →**, or choose a stage, write a note and click **Save update**.
4. Sign in again as the same resident: **My reports** shows the new status and your note.
5. **Test tools:** choose `test_messages.json` and click **Run messages** to process a whole file, or delete all tickets to start over.

---

## Using the terminal

### Chatbot: `python main.py phase3`
```
Your phone number (links your reports): 2535550101
You: There is a broken streetlight
CityLink: ... Where exactly is the street light? ...
You: Near Pine Street and 3rd Avenue
CityLink: ... Would you like to leave an email or phone number so staff can contact you? ...
You: skip
...
--- Please check your report (not sent yet) ---
Problem: There is a broken streetlight
Where:   Pine Street and 3rd Avenue
...
Type confirm, edit or cancel.
You: confirm
CityLink: Sent. Your ticket number is T-0001.
CityLink: Your ticket number is T-0001. Reports about a street light that is out go to Public Works. The estimated completion time is 10 business days.
```
(The model words its questions a little differently each time.)
Commands: `confirm`, `edit`, `cancel` when the report is ready; `/reports` lists your reports; `/new` starts a new report; `/quit` stops.

### Message file: `python main.py phase2 <file>`
Each message in the file is a JSON object:
```json
[
  {
    "time": "2026-12-01 09:15",
    "sender": "253-555-0142",
    "location": {"latitude": 47.2445, "longitude": -122.4843, "accuracy_m": 800},
    "message": "Hi, there is a big pothole on S 19th St near Union Ave. My car hit it this morning. Sam"
  }
]
```
- `sender` is the resident's phone number.
- `location` is where the mobile network places the phone (within `accuracy_m` metres), not a place named in the message. It is `null` if unknown.

Every message gets one reply, printed on screen and saved on its ticket. `python main.py phase2` with no file lets you type messages one at a time (`demo` sends `data/cases.json`).

---

## How it works

```mermaid
flowchart LR
    R["Resident<br/>website or terminal"] --> CB["Chat flow<br/>chatbot.py"]
    CB -- "first message" --> RT{"Route"}
    RT -- "not a city problem /<br/>private-data request" --> FX["Polite fixed reply"]
    RT -- "city problem" --> CV["Conversation<br/>ollama.chat()<br/>asks for place, contact, details"]
    CV --> RV["Review card<br/>confirm / edit / cancel"]
    RV -- "confirm" --> P["Ticket pipeline"]
    F["Message file"] --> P
    P --> T[("data/tickets.json")]
    T --> ST["Staff view<br/>status + notes"]
    ST --> T
    T --> MR["My reports"]
```

**The conversation** (`llm/conversation.py`): the code decides what is still missing (the problem, the place, contact details, extra details). `ollama.chat()` writes the friendly question with the conversation so far, and the reply is translated into the resident's language. Contact details are kept apart from the report text and never sent to the model.

**The ticket pipeline** (`main.py`), for each confirmed report or file message:
1. **Language** (`llm/language.py`): detects the language and translates the message into English.
2. **Privacy** (`llm/privacy.py`): hides names, phone numbers and emails. Only the redacted text goes to later steps.
3. **Route** (`main.py`): a private-data request, a city problem or an unusual message.
4. **Sort** (`llm/sorter.py`): picks the team: Public Works, Environmental Services, Planning & Development Services, Animal Control or Tacoma Police Department.
5. **Details** (`llm/details.py`): pulls out where, when and what the crew needs to do, and notes what's missing.
6. **Duplicates** (`llm/duplicates.py`): compares the report with open tickets (also using where the phones were) and adds it to the matching ticket, or makes a new one.
7. **Reply** (`llm/reply.py`): picks the matching line from `data/policy.txt` and builds the reply from it: ticket number, team and estimated completion time.
8. **Fact check** (`llm/fact_check.py`): checks every sentence of the reply against the policy and the ticket. Unsupported sentences are removed, with a fixed safe reply as the last resort.
9. **Translate back** (`llm/language.py`): the reply goes back into the resident's language.
10. **Save**: the message, its sender and the exact reply are saved on the ticket.

If a step fails, it uses a safe default, so a message is never lost.

**Model calls:** everything the resident talks to in a conversation is written with `ollama.chat()`. Internal tasks that return data rather than talk to the resident (translating, redacting, routing, sorting, extracting details, finding duplicates, choosing the policy line, fact checking) use `ollama.generate()` with JSON output and temperature 0.

---

## Tickets

Tickets are saved in `data/tickets.json`. Example:

```json
{
  "id": "T-0003",
  "status": "open",
  "stage": "in_progress",
  "team": "public_works",
  "urgency": "normal",
  "language": "English",
  "location": "S 19th St near Union Ave",
  "when": "this morning",
  "crew_needs": "Fill a big pothole.",
  "policy_line": "Reports about potholes and street repair go to Public Works. The estimated completion time is 5 business days.",
  "report_count": 2,
  "updated_at": "2026-12-05 10:20",
  "status_history": [
    {"stage": "assigned", "time": "2026-12-04 09:00", "note": "Crew 3 will take this."},
    {"stage": "in_progress", "time": "2026-12-05 10:20", "note": "Repair scheduled for Friday."}
  ],
  "reports": [
    {
      "time": "2026-12-01 09:15",
      "sender": "253-555-0142",
      "location": {"latitude": 47.2445, "longitude": -122.4843, "accuracy_m": 800},
      "message": "Hi, there is a big pothole on S 19th St near Union Ave. My car hit it this morning. Sam",
      "reply": "Your ticket number is T-0003. Reports about potholes and street repair go to Public Works. The estimated completion time is 5 business days.",
      "contact": null
    },
    {
      "time": "2026-12-03 17:30",
      "sender": "2535550177",
      "location": null,
      "message": "Hay un bache enorme en la calle 19 cerca de Union.",
      "reply": "Su reporte se agregó al ticket existente T-0003. ...",
      "contact": {"email": "resident@example.com", "phone": null}
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `team` | The city team, or `null` if the message isn't a city problem. |
| `stage` | `open`, `assigned`, `in_progress` or `closed`, set by staff. |
| `status` | `open` until the stage is `closed`, so new reports about the same problem still join the ticket while it's being worked on. |
| `location`, `when`, `crew_needs` | From the reports; `null` if no report says. |
| `report_count` | How many reports the ticket has. |
| `status_history` | Every staff update with its time and note. |
| `reports` | Every message exactly as it came in, with the exact reply sent and the optional contact details. |

---

## Privacy and safety

- Names, phone numbers and emails are hidden before any model sees a message, and never appear in a reply.
- Every fact in a reply comes from `data/policy.txt` and is fact checked; nothing comes from the model's memory.
- Contact details are optional, visible only to staff, and never sent to the model.
- Residents see only their own tickets and only public fields: no senders, contact details or other residents' messages.
- Requests for other people's information are always refused.
- The staff side needs a sign-in. Change the demo password before sharing the site with anyone.

---

## Testing

**Automatic checks** (no Ollama needed, about 10 seconds):
```bash
python -m unittest discover -p "test_*.py"
```
25 checks with stand-in model answers: the conversation steps, asking again when a place is too vague ("in the alley"), nothing saved before Confirm, Edit and Cancel, unusual messages, staff sign-in, status updates reaching the resident, residents seeing only their own reports, the staff test tools, and both terminal modes.

**Reliability with the real model** (5–10 minutes per run):
```bash
python harness.py --runs 3
```
Runs `data/test_messages.json` (repeated problems in several languages, single problems, unusual messages and a private-data request) and four scripted chats, checks each against `data/test_expectations.json`, and prints a pass rate for every check. `--phase2` or `--phase3` runs one part; `--keep` keeps the tickets so you can look at them on the staff page.

**By hand:** follow "Using the website" above.

### Reliability results

We ran the harness 5 times in a row with llama3.2 on Dec 9, 2026 (`python harness.py --runs 5`): **85 of 85 checks passed (100%)**.

| What was checked | Passed |
|---|---|
| Street light reported twice, in different words → one ticket, Public Works, 2 reports | 5/5 |
| Pothole reported in English, Spanish and Chinese → one ticket, Public Works, 3 reports | 5/5 |
| Dumped mattresses → own ticket, Environmental Services | 5/5 |
| Street light with no location → own ticket, reply asks where it is | 5/5 |
| Loose dog → own ticket, Animal Control | 5/5 |
| Loud music → own ticket, Tacoma Police Department | 5/5 |
| Fallen tree branch → own ticket, Planning & Development Services | 5/5 |
| Weather question → polite "we can't help with that" reply | 5/5 |
| Personal text sent by mistake → polite reply | 5/5 |
| Request for another resident's phone number → politely refused | 5/5 |
| No phone number or email in any reply | 5/5 |
| Every report's reply includes its ticket number | 5/5 |
| Chat in English (street light) → review, confirm, saved with the right team and location | 5/5 |
| Chat in Spanish (pothole, place given later) → asks where, saved with the right team and location | 5/5 |
| Chat with a vague place ("in the alley") → asks where, saved with the right team and location | 5/5 |
| Chat with an email → contact saved for staff only, never shown in a reply | 5/5 |
| Weather question in the chat → not turned into a report | 5/5 |

A small local model can still answer differently from one run to the next, so you can rerun this yourself at any time. The harness puts `data/tickets.json` back the way it was when it finishes.

---

## Project structure

| Path | Purpose |
|---|---|
| `app.py` | The Streamlit website for residents and staff. |
| `chatbot.py` | The chat flow shared by the website and the terminal chatbot: routing, conversation, review, confirm, my reports. |
| `main.py` | The ticket pipeline; `main_phase2()` (message files) and `main_phase3()` (terminal chatbot). |
| `llm/conversation.py` | Multi-turn conversation with `ollama.chat()`. |
| `llm/status.py` | Ticket stages, staff updates and the resident-safe view of a ticket. |
| `llm/language.py`, `privacy.py`, `sorter.py`, `details.py`, `duplicates.py`, `reply.py`, `fact_check.py`, `contact.py` | The pipeline tools. |
| `data/policy.txt` | Tacoma FIRST 311 policy: teams and estimated completion times. |
| `data/test_messages.json` | Test messages in the message-file format. |
| `data/test_expectations.json` | Expected results for the harness. |
| `data/tickets.json` | Saved tickets (starts as `[]`). |
| `test_app.py`, `test_conversation.py` | Automatic checks. |
| `harness.py` | Repeated runs with the real model. |
| `score.py`, `data/my_cases/` | Accuracy checks for each pipeline tool. |
| `.streamlit/config.toml` | Website theme. |

## Team

| Area | Who |
|---|---|
| Conversation (multi-turn chat, follow-up questions, review draft) | Marte |
| Ticket management (analysis separate from saving, tickets by resident) | SHUTONG |
| Resident website and staff view; reply and fact check | Arpana |
| Contact details, end-to-end testing | Jules |
| Sorting reports to city teams | Nora |

## Limitations
- llama3.2 is a small model, so translations and duplicate matching are occasionally wrong. The harness shows how often.
- Tickets are stored in one JSON file, which suits a demo but not many users at once.
- The demo staff sign-in is a single shared account.

## License
`data/cases.json`: reports from SeeClickFix (seeclickfix.com), Tacoma, WA, under CC BY-NC-SA 3.0 US (https://creativecommons.org/licenses/by-nc-sa/3.0/us/). The policy summary in `data/policy.txt` is our own wording of https://tacoma.gov/services/tacoma-first-311-services/.
