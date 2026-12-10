# Parts C and D: CityLink 311 website (residents and staff)

One website with two sides. The **Start page** has two cards: *Report or track a problem* (residents) and *Staff sign in*. The top bar's **← Start page** / **Sign out** button goes back.

## Run

Open the Ollama app (model `llama3.2`), then from the project folder:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The site opens in your browser at http://localhost:8501. Press Ctrl+C in the terminal to stop it.
Start a fresh demo with `data/tickets.json` set to `[]` (or use Staff > Test tools > Delete all tickets).

**Staff login:** username `staff`, password `cl311demo`.
To use your own, set them before starting:
`$env:CL311_STAFF_USER="..."; $env:CL311_STAFF_PASSWORD="..."`

## Resident (Part C): no login, phone number required

- **Phone page:** the resident types their phone number (at least 10 digits). It links their reports, and only staff can see it. **← Start page** switches to another resident.
- **Report a problem:** a chat in any language, with a progress tracker (Describe → Where → Contact → Details → Review) and example buttons (💡 Street light out, 🕳️ Pothole, 🗑️ Dumped trash).
  - The first message goes through the Phase 2 routing (`analyze_report`). An unusual message (e.g. the weather) or a private-data request gets its polite fixed reply right away and is saved with team null. An emergency shows "For an emergency, call 911." at once.
  - A city problem continues with Part A (`new_session`, `handle_turn`, using `ollama.chat()`), which asks for a missing location, optional contact details and anything else.
- **Review card:** shows the problem, where, when and what the crew needs to do, plus whether contact details were given (never the details themselves). **Confirm and send** saves it with Part B's `submit_report` and shows a success card with the ticket number and the policy-based reply. **Edit** corrects the problem, place or time. **Cancel** discards it, and nothing is saved.
- **My reports:** the resident's own tickets (Part B's `list_tickets_for_sender`), each as a card with a status badge, a four-step tracker, the city estimate and a timeline of staff notes.

## Staff (Part D): username and password

- **Tickets:** count cards (Open, Assigned, In Progress, urgent), filters by team and status, and a ticket table. **Open a ticket** to see every report (time, sender, message, reply sent) and the contact details (staff only).
- **Update status:** one click on **Move to {next stage} →**, or pick any stage with a progress note and **Save update**. Each update saves the time and note in the ticket's history, and the resident sees it under My reports.
- **Test tools:** run a messages file (such as `data/test_messages.json`, or an uploaded JSON file in the README format) through the full Phase 2 pipeline, the same as `python main.py <file>`, and see each reply. **Delete all tickets** resets the demo data.

## How to run each part (for graders)

| What | Command |
|---|---|
| **Phase 2 assistant** (`main_phase2`): one message in, one reply out, as in Phase 2 | `python main.py phase2 data/test_messages.json` (runs the whole file, no typing) or `python main.py phase2` (type messages; `demo` sends `data/cases.json`) |
| **Phase 3 chatbot in the terminal** (`main_phase3`) | `python main.py phase3` (or just `python main.py`): type your phone number, describe a problem, answer the questions, then type `confirm`, `edit` or `cancel`. `/reports` lists your reports, `/new` starts again, `/quit` stops |
| **Website** (the same Phase 3 chatbot, plus the staff side) | `python -m streamlit run app.py` |

Start each test with `data/tickets.json` set to `[]`.

## How to test

1. **Automatic checks, no Ollama needed (a few seconds):**
   ```powershell
   python -m unittest discover -p "test_*.py" -v
   ```
   25 checks with stand-in model answers: Part A's 11 conversation checks (`test_conversation.py`) and 14 in `test_app.py` (vague places like "in the alley" make it ask where; phone required; nothing saved before Confirm, contact hidden; Edit and Cancel; unusual message; staff login; a status update reaches the resident; example and next-step buttons; residents see only their own reports; Staff Test tools; `python main.py phase2 <file>` runs with no typing; `python main.py phase3` saves only after `confirm`). They back up and restore `data/tickets.json`.
2. **Test harness with the real model:** `python harness.py --runs 3` runs the Phase 2 test file and four scripted Phase 3 chats, checks each rubric item (repeated problems on one ticket, right teams, unusual and private replies, no contact details in replies, chatbot saves the right team and location) and prints pass rates. Expected answers are in `data/test_expectations.json`. `--phase2` / `--phase3` run one part; `--keep` keeps the tickets for the staff page.
3. **Phase 2 with the real model:** `python main.py phase2 data/test_messages.json`, then look at `data/tickets.json` (or the staff Tickets tab).
4. **Phase 3 with the real model:** `python main.py phase3`, or on the website as a resident: click **💡 Street light out**, answer "skip" and "no", and confirm. Sign in as staff, set the ticket to In Progress with a note, then check My reports as the resident.

## Files

| File | Purpose |
|---|---|
| `app.py` | The Streamlit website (resident and staff sides). |
| `chatbot.py` | The Phase 3 chatbot flow (routing, Part A chat, confirm / edit / cancel, my reports), shared by the website and `python main.py phase3`. |
| `main.py` | `main_phase2()` (the Phase 2 assistant) and `main_phase3()` (the terminal chatbot); `python main.py phase2 <file>` / `phase3`. |
| `llm/status.py` | Ticket stages, staff updates (`update_stage`) and the resident-safe view of a ticket (`public_ticket`). No UI, so it can be tested on its own. |
| `test_app.py` | The automatic website and terminal checks (stand-in models, no Ollama). |
| `harness.py` | Repeated runs with the real model and pass rates per rubric item. |
| `data/test_expectations.json` | What the harness expects for each test message and scripted chat. |
| `.streamlit/config.toml` | Site colours and theme; turns off Streamlit's usage stats. |

## New ticket fields

| Field | Meaning |
|---|---|
| `stage` | `open`, `assigned`, `in_progress` or `closed`. |
| `status` | Stays `open` until the stage is `closed`, so Duplicates still adds repeat reports to Assigned and In Progress tickets. |
| `updated_at` | Time of the last staff update. |
| `status_history` | Every staff update: `{"stage", "time", "note"}`. |
| `reports[].contact` | The optional contact from the chat (`{"email", "phone"}`), staff only. |

## Privacy

- Contact details are saved on the report for staff, and are never shown on resident pages or sent to an LLM.
- My reports shows only the resident's own tickets, and only public fields: no senders, contact details or other residents' messages.
- Progress notes are shown to the resident, so staff should not put personal details in them.
- The staff side needs a login. The demo password is for local grading only: set your own before sharing the site.
- The site says it is a student prototype, not an official City of Tacoma service.
