# CL311 team progress

Last updated: Dec 3, 2026

## How to run
1. Open Ollama (model: llama3.2).
2. `python -m pip install -r requirements.txt`
3. Score one tool: `python score.py <tool>`  (sorter, privacy, fact_check, details, language)
4. Full assistant: `python main.py` (Phase 2: will read a JSON file of messages)

## Pipeline (order main.py calls the tools)
Language (translate_inbound) → Privacy (redact) → Sorter (sort_report) → Details (extract_details)
→ Duplicates (find_duplicate) → Reply (write_reply) ⇄ Fact Checking (check_reply)
→ Language (translate_reply) → save data/tickets.json

## Status
| Part | File | Owner | Status |
|---|---|---|---|
| Sorter + main.py integration | llm/sorter.py, main.py | Nora | Sorter pushed; main.py in progress |
| Privacy + private-data requests | llm/privacy.py | Jules | Phase 1 pushed |
| Reply + Fact Checking | llm/reply.py, llm/fact_check.py | Arpana | Done and pushed (fact check 39/40) |
| Details + Duplicates | llm/details.py, llm/duplicates.py | Marte | Details pushed; duplicates to do |
| Language + end-to-end test | llm/language.py, test file | (name) | Phase 1 pushed; test file to do |

## What reply.py and fact_check.py need from main.py
- Add the new report (with "time") to ticket["reports"] before calling write_reply and check_reply.
- Use None (not "") for a missing location.
- Unusual messages and private-data requests skip write_reply and check_reply.

## Still to do for Phase 2
- [ ] duplicates.py: find_duplicate
- [ ] main.py: read the JSON file, new ticket format, no y/n prompt, save even if a tool fails
- [ ] Route unusual messages and private-data requests
- [ ] Test file with 13 messages and a full run from tickets.json = []

## Phase 3 ideas
Priority ranking, ticket status tracker, resident feedback, test harness, website (Arpana).