# CL311 team progress

Last updated: Dec 3, 2026 (evening) · Phase 2 due **Fri Dec 4, 11:00 pm**

## How to run
1. Open the Ollama app (model: llama3.2). If the model is missing:
   `python -c "import ollama; ollama.pull('llama3.2'); print('done')"`
2. `python -m pip install -r requirements.txt`
3. Score one tool: `python score.py <tool>`  (sorter, privacy, fact_check, details, language)
4. Full assistant on a test file: reset `data/tickets.json` to `[]`, then `python main.py data/test_messages.json`
   (or `python main.py` to type messages yourself)

On Windows, if `python` opens the Microsoft Store, use `py` instead.

## Pipeline (order main.py calls the tools)

```mermaid
flowchart TD
    IN["Message from JSON file<br/>time, sender, phone location, message"] --> LANG1["Language<br/>translate_inbound"]
    LANG1 --> PRIV["Privacy<br/>redact"]
    PRIV --> ROUTE{"Route<br/>is_private_request<br/>is_city_problem"}

    ROUTE -- "private request" --> FIXP["Polite refusal<br/>(fixed reply)"]
    ROUTE -- "unusual" --> FIXU["Polite 311 reply<br/>(policy sentences only)"]
    ROUTE -- "report" --> SORT["Sorter<br/>sort_report: team, urgency"]

    SORT --> DET["Details<br/>extract_details<br/>backup: street names in text"]
    DET --> DUP{"Duplicates<br/>find_duplicate<br/>backup: nearby phone GPS"}
    DUP -- "same problem" --> ADD["Add report to open ticket<br/>report_count + 1"]
    DUP -- "new problem" --> NEW["New ticket"]
    ADD --> REPLY["Reply<br/>write_reply"]
    NEW --> REPLY
    REPLY --> FACT{"Fact Checking<br/>check_reply"}
    FACT -- "unsupported sentence" --> REPLY
    FACT -- "supported" --> EMG["Emergency?<br/>add 'For an emergency, call 911.'"]

    FIXP --> NULL["Ticket with team null"]
    FIXU --> NULL
    EMG --> LANG2["Language<br/>translate_reply"]
    NULL --> LANG2
    LANG2 --> CHECK["Check: no phone or email in reply"]
    CHECK --> SAVE[("data/tickets.json<br/>report + exact reply saved")]

    classDef tool fill:#EEEDFE,stroke:#534AB7,color:#26215C
    classDef team fill:#E1F5EE,stroke:#0F6E56,color:#04342C
    classDef fixed fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
    class LANG1,PRIV,SORT,DET,FACT,LANG2 tool
    class DUP,REPLY,ROUTE team
    class FIXP,FIXU,NULL,CHECK,EMG fixed
```
Purple = Phase 1 role tools · Green = Phase 2 team parts · Grey = fixed steps in main.py.
If a tool fails, main.py uses a safe default for that step, so every message is still saved.

**In words:**
Language (translate_inbound) → Privacy (redact) → Route: is_private_request / is_city_problem
→ **report:** Sorter (sort_report) → Details (extract_details; backup: street names in the text)
  → Duplicates (find_duplicate; backup: open tickets sent from nearby phones) → Reply (write_reply) ⇄ Fact Checking (check_reply)
  → "For an emergency, call 911." first if urgency is emergency
→ **unusual / private request:** fixed polite reply, ticket with team null
→ Language (translate_reply) → check the reply has no phone/email → save the report and the exact reply in data/tickets.json

## Who does what
| Part | File | Owner | Status |
|---|---|---|---|
| Sorter + main.py features: read the JSON file, README ticket format, route for unusual messages | llm/sorter.py, main.py | Nora | Done: Sorter, emergency "call 911" step; JSON input, ticket format and unusual route finished in integration. To fix: tree problems → Planning & Development |
| Privacy + private-data requests | llm/privacy.py | Jules | Done: `redact` and `is_private_request`; private-data requests get a polite refusal and are saved |
| Reply + Fact Checking | llm/reply.py, llm/fact_check.py | Arpana | Done: policy-line reply, days left for repeats, asks for missing location, same estimate for repeats; fact check 39/40 |
| **Integration coordinator, editor of main.py** | main.py | Arpana | Integrated main.py pushed; real-model test run passed (Dec 3) |
| Details + Duplicates | llm/details.py, llm/duplicates.py | Marte | Done: Details and Duplicates (repeats join one ticket in the test run) |
| Language + end-to-end test | llm/language.py, data/test_messages.json | SHUTONG | Done: translation both ways (Spanish, Chinese tested). To fix: keep team names exact; check and extend the test file |

**main.py rule:** the integrated main.py is on `main`. Arpana is the only editor of main.py now.
If you need something changed in main.py, message Arpana. Keep your own code in your own `llm/` file.
Always `git pull` before you start, and test from an empty `data/tickets.json` before you push.

## Agreed formats (code against these)

**Incoming message** (one item of the JSON list, from the README):
```json
{"time": "2026-12-01 09:15", "sender": "253-555-0142",
 "location": {"latitude": 47.2445, "longitude": -122.4843, "accuracy_m": 800},
 "message": "Hi, there is a big pothole on S 19th St near Union Ave. Sam"}
```

**Ticket** (saved in data/tickets.json):
```json
{"id": "T-0003", "status": "open", "team": "public_works", "urgency": "high",
 "text": "<redacted English text of the first report, used by duplicates>",
 "location": "S 19th St near Union Ave", "when": "this morning", "crew_needs": "Fill a big pothole.",
 "report_count": 2,
 "reports": [{"time": "...", "sender": "...", "location": {...}, "message": "...", "reply": "..."}]}
```
- `team` is null for a message that is not a city problem.
- `location`, `when`, `crew_needs` are **None (null), not ""**, when no report gives them.

**Message type** (decided at the start of main.py): `"report"`, `"unusual"` or `"private_request"`.

**Functions**
| Function | Input | Output |
|---|---|---|
| `translate_inbound(message)` | str | `{"language", "english", "back_translation"}` |
| `redact(text)` | str | `{"redacted_text", "items_hidden"}` |
| `is_private_request(text)` | str | True / False |
| `sort_report(report)` | str | `{"team", "urgency"}` |
| `extract_details(report)` | str | `{"location", "when", "crew_needs"}` |
| `find_duplicate(report, team, location, tickets)` | str, str, str or None, list | `{"duplicate_of": "T-0003" or None}` |
| `write_reply(ticket, already_reported, unsupported)` | dict, bool, list | str (English reply) |
| `check_reply(reply, ticket)` | str, dict | `{"supported", "claims"}` |
| `fixed_reply(ticket)` | dict | str (no LLM call) |
| `translate_reply(reply, language)` | str, str | `{"translated_reply"}` |

## How main.py uses reply.py and fact_check.py (done in integration)
- The new report (with its `"time"`) is added to `ticket["reports"]` **before** `write_reply` and `check_reply`:
  they use the first report's time as "opened" and the last report's time as "now" to work out the days left.
  After the reply is translated, it is saved in that same report's `"reply"` field.
- A missing location is None (not ""), so the reply asks for the street name.
- Unusual messages and private-data requests skip `write_reply` and `check_reply` (fixed replies).

## Still to do for Phase 2
- [x] duplicates.py: `find_duplicate` (Marte)
- [x] main.py: read the JSON file, README ticket format, no y/n prompt
- [x] main.py: route for unusual messages (`is_city_problem`)
- [x] main.py: private-data requests get a polite refusal (Jules)
- [x] main.py: save private-data and unusual messages too (team null), and never lose a report if a tool fails
- [x] main.py: emergencies get "For an emergency, call 911." AND a saved ticket
- [x] main.py: location backups for repeats: street names in the text, then phone GPS (nearby open tickets)
- [x] reply.py: a repeated report keeps the ticket's first policy line, so the estimate stays the same
- [x] Starter test file `data/test_messages.json` with 13 messages: 2 repeated problems (2 and 3 messages, English/Spanish/Chinese), 5 single, 2 unusual, 1 private-data request (role E: check it and add more)
- [x] Full run from `data/tickets.json` = `[]` with the real model (Dec 3): pothole in English/Spanish/Chinese
      on one ticket with 3 reports, street light on one ticket with 2; singles, unusual and private-data
      messages all handled; 10 tickets for 13 messages
- [ ] Sorter: "tree branch blocking the sidewalk" goes to Public Works; tree problems should be Planning & Development (Nora)
- [ ] Language: keep team names exact in translations ("Obras Públicas", "公共工程部") (SHUTONG)
- [ ] SHUTONG: one merge commit for the rubric
- [ ] Friday: final run from `[]`, reset `data/tickets.json` to `[]`, push, submit https://github.com/Enhancer18/cl311 on Canvas
- [ ] Everyone: own commits **and at least one merge** in the repo history (rubric, 1 point each)
- [ ] Everyone: code description and peer evaluation on Canvas (separate submissions)

## Phase 3 ideas
Priority ranking, ticket status tracker, resident feedback, test harness, website (Arpana).

---

# Git guide for the team

Run every command in the **project folder** (the one with `main.py` in it), for example:
```
cd "C:\Users\<you>\...\cl311-team"
```

## One-time setup
```
git config --global user.name "Your Full Name"
git config --global user.email "the-email-on-your-github-account"
git config --global pull.rebase false
git config --global core.editor notepad
git clone https://github.com/Enhancer18/cl311.git cl311-team
cd cl311-team
```
- `pull.rebase false` makes `git pull` create a **merge**, which the rubric needs.
- `core.editor notepad` opens merge messages in Notepad instead of Vim.
- First accept the collaborator invitation from your email, or you can't push.

**Windows: "git is not recognized"?** Install it with `winget install -e --id Git.Git`, then close
and reopen the terminal. If it still isn't found: `$env:Path += ";C:\Program Files\Git\cmd"`

## Every time you work: pull, edit, add, commit, pull, push
```
git pull                                  # 1. get your teammates' latest work first
                                          # 2. edit and SAVE your file (Ctrl+S), test it
git status                                # 3. see what changed (red = not added yet)
git add llm/yourfile.py                   # 4. choose the files to save (or: git add .)
git commit -m "Short message about what you did"   # 5. save a snapshot on your computer
git pull                                  # 6. join your snapshot with teammates' new work (this is your merge)
git push                                  # 7. send it to GitHub
```
Then check https://github.com/Enhancer18/cl311/commits/main: your commit should be at the top.

## What the messages mean
| You see | What it means | What to do |
|---|---|---|
| `Everything up-to-date` after push | Nothing new to send: you didn't commit, or the file didn't change | `git status`. If your file is listed, do `git add` and `git commit`, then push. If "nothing to commit", check you saved the file in **this** folder. |
| `nothing to commit, working tree clean` | Git sees no change | Did you save (Ctrl+S)? Is the file in `cl311-team`, not another folder? |
| `Please tell me who you are` | Name and email not set | Run the two `git config --global user...` lines |
| `fatal: not a git repository` | You're in the wrong folder | `cd` into `cl311-team` |
| `rejected ... fetch first` on push | A teammate pushed before you | `git pull`, then `git push` again |
| An editor opens after `git pull` | Git is making a merge commit (good, that's your rubric merge) | Notepad: just close it and Save. Vim: press `Esc`, type `:wq`, press Enter |
| `E325: ATTENTION ... swap file` (Vim) | An old editor was left open | Press `D`, then `Esc`, `:wq`, Enter |
| `CONFLICT (content): Merge conflict in <file>` | Two people changed the same lines | Open the file and find the `<<<<<<<`, `=======` and `>>>>>>>` lines. Keep the right code, delete those marker lines, save, then `git add <file>`, `git commit`, `git push`. Ask the file's owner if unsure. |
| `Permission denied` / `403` on push | Not a collaborator yet, or cloned the wrong repo | Accept the invitation. `git remote -v` must show `Enhancer18/cl311`. |

## Useful commands
```
git status                     # what changed
git diff                       # exact lines changed (press q to quit)
git log --oneline              # list of commits (press q to quit)
git log --oneline --graph      # shows merges as joined lines
git log --merges --author="Your Name" --oneline   # check you have a merge
git remote -v                  # which GitHub repo this folder uses
```
**Never** use `git push --force`. It can delete teammates' work.
