# CL311 team progress: Phase 3

Last updated: Dec 9, 2026 · Phase 3 due **Fri Dec 11, 11:00 pm** · Work and submit on the branch **`Phase-3`**
Branch URL to submit: `https://github.com/Enhancer18/cl311/tree/Phase-3`

## What CityLink 311 does now

Residents report city problems by **chatting** in any language. The chatbot asks for anything missing (where it is, optional contact details), shows the report for review, and only saves it when the resident confirms. Each problem gets one ticket, with the right team, a policy-based reply and an estimate. Residents track their tickets, and **city staff** sign in to see every ticket and move it through **Open → Assigned → In Progress → Closed** with notes the resident can read. The Phase 2 assistant (one message in, one reply out) still works for the test file.

## Quick start

One time:
```
git checkout Phase-3
git pull
python -m pip install -r requirements.txt
```
Open the **Ollama** app (model `llama3.2`; if it's missing: `python -c "import ollama; ollama.pull('llama3.2')"`).
On Windows, if `python` opens the Microsoft Store, use `py`.

## Ways to run it

| What | Command | Notes |
|---|---|---|
| **Website** (residents + staff) | `python -m streamlit run app.py` | Opens http://localhost:8501. Staff login: **staff / cl311demo**. If asked for an email, just press Enter |
| **Phase 3 chatbot** in the terminal (`main_phase3`) | `python main.py phase3` (or `python main.py`) | Type a phone number, chat, then `confirm`, `edit` or `cancel`. `/reports`, `/new`, `/quit` |
| **Phase 2 assistant** (`main_phase2`) | `python main.py phase2 data/test_messages.json` | Runs the whole file with no typing. `python main.py phase2` lets you type messages |
| **Automatic checks** (no Ollama) | `python -m unittest discover -p "test_*.py"` | About 10 seconds |
| **Test harness** (real model) | `python harness.py --runs 3` | Pass rates per rubric item. See "Testing guide" |

Start a clean test with `Set-Content data\tickets.json "[]"`, or Staff → Test tools → Delete all tickets.

## How it fits together

```mermaid
flowchart LR
    R["Resident<br/>website or terminal"] --> CB["chatbot.py<br/>Phase 3 chat flow"]
    CB -- "first message" --> RT{"Route<br/>analyze_report"}
    RT -- "unusual / private" --> FX["Polite fixed reply<br/>ticket, team null"]
    RT -- "city problem" --> A["Part A: conversation.py<br/>ollama.chat() asks for<br/>location, contact, details"]
    A --> RV["Review card<br/>confirm / edit / cancel"]
    RV -- "confirm" --> B["Part B: submit_report<br/>Phase 2 engine"]
    F["Test file<br/>main.py phase2"] --> B
    B --> T[("data/tickets.json")]
    T --> S["Staff view<br/>status + notes"]
    T --> MR["My reports<br/>(resident)"]
    S --> T

    classDef p3 fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    classDef p2 fill:#EEEDFE,stroke:#534AB7,color:#26215C
    class CB,A,RV,S,MR p3
    class RT,B,F,FX p2
```
Green = Phase 3 · Purple = Phase 2 engine (translate → redact → route → sort → details → duplicates → reply ⇄ fact check → translate back → save).

## Who does what (Phase 3)

| Part | Owner | Files | Status |
|---|---|---|---|
| A: Conversation flow (multi-turn chat, missing details, draft, confirm/cancel) | Marte | `llm/conversation.py`, `PART_A.md`, `test_conversation.py` | ✅ Done, merged into `Phase-3` |
| B: Ticket management & integration (analysis separate from saving, lookup by sender) | SHUTONG | `main.py` (`analyze_report`, `submit_report`, `list_tickets_for_sender`) | ✅ Done |
| C: Resident website (chat, review card, my reports, status details) | Arpana | `app.py`, `chatbot.py` | ✅ Done |
| D: Staff view (ticket list, 4-stage status, times, notes, login) | Arpana | `app.py`, `llm/status.py` | ✅ Done |
| E: Contact information & delivery (optional contact, whole-workflow testing, demo prep) | Jules | `llm/contact.py`, testing | 🔄 Contact saving done; **run the testing guide below** and report results |
| Sorter fixes from Phase 2 feedback | Nora | `llm/sorter.py` | ✅ Tree problems now go to Planning & Development |
| `main_phase2()` / `main_phase3()`, test harness | Arpana | `main.py`, `harness.py`, `test_app.py` | ✅ Done |

## Testing guide

Do these in order. Paste your results in the team chat (or tell the person who owns the part that failed).

### Level 1: automatic checks (no Ollama, ~10 seconds)
```
python -m unittest discover -p "test_*.py"
```
✅ Expected: `Ran 22 tests ... OK`. These use stand-in model answers, so they check our code (flows, saving, privacy, login), not the model.

### Level 2: test harness with the real model (~5–10 minutes per run)
```
python harness.py --runs 3
```
It runs `data/test_messages.json` (Cidney's test types) and 4 scripted chats, checks each rubric item, and repeats it 3 times. It puts `data/tickets.json` back afterwards (add `--keep` to look at the last run on the staff page).

How to read it:
- `PASS` / `FAIL` lines show each check with details (which tickets, which team).
- The **Summary** shows e.g. `3/3  Repeated: Pothole in English, Spanish and Chinese`. The rubric's top mark needs **more than 95%**, so anything below 3/3 needs a look.
- `--phase2` or `--phase3` runs only one part.

What it checks (from `data/test_expectations.json`):

| Rubric item | Harness checks |
|---|---|
| 2 repeated problems | Street light (msgs 1, 11) and pothole in 3 languages (msgs 2, 6, 13) each on ONE ticket, right team, right `report_count` |
| 5 single problems | Messages 3, 4, 5, 8, 9 each on their own ticket with the right team; message 4 (no location) asks for the street |
| 2 unusual messages | Messages 7 and 12 get the polite fixed reply, team null |
| Private-data request | Message 10 gets the polite refusal |
| Privacy | No phone number or email in any reply; every report's reply has its ticket number |
| Phase 3 chatbot | English street light and Spanish pothole chats reach review and save with the right team and location; contact details saved for staff but hidden from replies; a weather question is not a report |

### Level 3: manual walkthrough (~10 minutes, good for the video too)
Start with `Set-Content data\tickets.json "[]"` and `python -m streamlit run app.py`.

**Resident** (Start page → *Report or track a problem*, phone `2535550101`):
- [ ] Click the **💡 Street light out** example → it asks for contact (optional) → type `skip` → `no` → the review card shows Where = Pine St.
- [ ] Click **Edit**, change Where, **Save changes** → the card updates. Click **Confirm and send** → big ticket number + policy reply.
- [ ] New report: `Hay un bache enorme en mi calle.` → it asks where (in Spanish) → `S 19th St cerca de Union Ave` → finish and confirm.
- [ ] New report: `What's the weather this weekend?` → polite "we can only help with city services" reply, no review card.
- [ ] New report: `A huge sinkhole opened on Pearl St, a car almost fell in` → 🚨 "For an emergency, call 911." appears.
- [ ] **My reports** shows your tickets with the status tracker.

**Staff** (← Start page → *Staff sign in*, `staff` / `cl311demo`):
- [ ] A wrong password is refused.
- [ ] The counts and the ticket list show your tickets; filters work.
- [ ] Open a ticket → **Move to Assigned →** → then set **In Progress** with a note → **Save update**.
- [ ] Contact details show only here (expand a report).
- [ ] Back as the resident: **My reports** shows In Progress and the note.

**Phase 2**:
- [ ] `python main.py phase2 data/test_messages.json` runs all 13 messages with no typing; check the replies.
- [ ] Or: Staff → **Test tools** → `test_messages.json` → **Run messages**, then look at Tickets.

### Reporting a problem
Paste: the command or the steps you did, what you expected, what you saw (copy the terminal output or a screenshot), and the harness line that failed.

## Known issues and to-do before Friday
- [ ] **Duplicates reliability:** in one run, message 11 ("Light pole on Pearl St at 26th") made a new ticket instead of joining the street light ticket, and its reply picked the wrong policy line. Check with `python harness.py --runs 3 --phase2` (Marte / Arpana).
- [ ] **Translation wording:** Spanish and Chinese replies sometimes change team names or mix in English words (SHUTONG).
- [ ] **Run the testing guide** (Jules, part E) and share the harness summary.
- [ ] **README rewrite** for Phase 3: self-contained, a video thumbnail at the top, no "what's new in Phase 3" section. `PART_A.md` and `PART_C_D.md` have the content to reuse.
- [ ] **Explainer video** (5 min or less): show every new feature (chatbot, review card, my reports, staff login and status updates) plus the core Phase 2 behaviour. The Level 3 walkthrough is a good script.
- [ ] **Submit** the `Phase-3` branch URL on Canvas (one person).
- [ ] Everyone: own commits and a merge on `Phase-3`, peer evaluation, individual contribution.

## Ticket format (Phase 3 fields added)

```json
{"id": "T-0003", "status": "open", "stage": "in_progress", "team": "public_works", "urgency": "high",
 "language": "English", "text": "<redacted English text, used by Duplicates>",
 "location": "S 19th St near Union Ave", "when": "this morning", "crew_needs": "Fill a big pothole.",
 "policy_line": "Reports about potholes and street repair go to Public Works. ...",
 "report_count": 2, "updated_at": "2026-12-09 16:10",
 "status_history": [{"stage": "assigned", "time": "...", "note": "..."}],
 "reports": [{"time": "...", "sender": "2535550101", "location": {...} or null,
              "message": "...", "reply": "...", "contact": {"email": "...", "phone": null} or null}]}
```
- `stage`: open, assigned, in_progress or closed. `status` stays `open` until the stage is closed, so Duplicates still joins repeat reports to tickets that are being worked on.
- `contact` is for staff only: never shown to residents or sent to the model.
- Missing values are `null`, not `""`.

---

# Git guide for the team

Work on **`Phase-3`**, not `main` (main is our graded Phase 2).

## One-time setup
```
git config --global user.name "Your Full Name"
git config --global user.email "the-email-on-your-github-account"
git config --global pull.rebase false
git config --global core.editor notepad
git clone https://github.com/Enhancer18/cl311.git cl311-team
cd cl311-team
git checkout Phase-3
```
**Windows: "git is not recognized"?** `winget install -e --id Git.Git`, reopen the terminal, or run `$env:Path += ";C:\Program Files\Git\cmd"`.

## Every time you work
```
git checkout Phase-3                      # make sure you're on the Phase 3 branch
git pull                                  # get teammates' latest work first
                                          # edit, SAVE (Ctrl+S) and test
git status                                # see what changed
git add <your files>                      # not "git add ." if there are stray files
git commit -m "Short message about what you did"
git pull                                  # joins your work with theirs (this is your merge)
git push
```
Before pushing, put `data/tickets.json` back to `[]`.

## What the messages mean
| You see | What to do |
|---|---|
| `Everything up-to-date` after push | You didn't commit, or the file didn't change. Run `git status` |
| `Your local changes ... would be overwritten by checkout` | Usually `data/tickets.json`: `git checkout -- data/tickets.json`, then try again |
| `fatal: not a git repository` | `cd` into the `cl311-team` folder |
| `rejected ... fetch first` | `git pull`, then `git push` |
| An editor opens after `git pull` | It's a merge commit (good). Save and close Notepad; in Vim press `Esc`, type `:wq`, Enter |
| `CONFLICT ... Merge conflict in <file>` | Open the file, keep the right code between `<<<<<<<`, `=======`, `>>>>>>>` and delete those lines, then `git add <file>`, `git commit`, `git push`. Ask the file's owner if unsure |

## Useful commands
```
git branch --show-current       # which branch you're on (should be Phase-3)
git log --oneline --graph       # history, with merges
git diff                        # exact changes (press q to quit)
```
**Never** use `git push --force`.
