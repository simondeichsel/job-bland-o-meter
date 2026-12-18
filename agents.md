# agents.md: instructions for coding agents

Read this file completely before you change anything. [contracts.md](contracts.md) is the source of truth for every data shape. If a task conflicts with this file or the contracts, stop and ask.

## 1. Project purpose

**Job Bland-o-Meter** fetches job postings from the Arbeitnow API, uses **one** LLM call per posting to quote verifiable facts and tag every sentence as specific, generic or admin, validates the result, and appends one row per posting to a Google Sheet labelled `clear / some details / vague`. The label says how much the posting lets the reader decide, **not** whether the job is good.

This is an **integration**, not an agent. The program follows a fixed pipeline. The LLM is one step inside it and does not decide what happens next.

## 2. Active scope

| Day | Work | Status |
|---|---|---|
| 1 | Contracts, agents.md, success criteria, system flow | done |
| 2 | Repo setup, `source_client.py`, `input_validation.py`, `sheets_client.py` + mock destination, tests without the LLM | done |
| 3 | `llm_transform.py` (prompt, OpenAI / OpenRouter / Cohere / Replay), `llm_validation.py`, `scoring.py`, `evidence.py`, `integration.py`, end-to-end run | done |
| 4 | Failure-case tests and evidence, real 20-row run to Sheets, `--demo` without key, blind label check script | done |
| 5 | Clean-environment run, README quick start, specificity check by sentence tags (labels `clear / some details / vague`), presentation | software done; presentation next |

Only work on the current day's row unless I say otherwise. Update the status column when a day's work is done.

## 3. System contracts (summary)

Full detail: [contracts.md](contracts.md). Flow and trust boundaries: [docs/system-flow.md](docs/system-flow.md).

- **Input:** Arbeitnow job record. Required: `slug`, `company_name`, `title`, `description` (≥ 300 chars after HTML removal), `url` (https), `created_at` (int). Optional: `remote`, `location`, `tags`, `job_types`.
- **LLM:** receives only `title`, `company_name`, and `description_text` split by code into numbered sentences. Returns `facts` (8 keys), `sentence_tags` (S / G / A for every sentence), `telling_sentences` (up to 3 numbers), `summary`. Every quote must occur word for word in `description_text`. Unknown facts are `null` / `[]` / `"not_stated"`. A sentence is S only if it says something about the job that cannot be guessed from the company and the title.
- **General rule:** never hide a posting because of one bad fact, never write a wrong fact. A fact that fails a check is removed (logged as a warning), the posting stays. Only an unusable answer (invalid JSON, missing keys, wrong shape, API error) keeps a posting out of the sheet, and the next run retries it.
- **Output:** one row with 18 fixed columns in tab `jobs`. `job_id` is unique.
- **Error codes:** `INPUT_MISSING_FIELD`, `INPUT_INVALID_TYPE`, `INPUT_INVALID_VALUE`, `INPUT_TOO_SHORT`, `DUPLICATE_SOURCE_RECORD`, `SOURCE_API_ERROR`, `LLM_INVALID_JSON`, `LLM_MISSING_FIELD`, `LLM_INVALID_VALUE`, `LLM_QUOTE_NOT_IN_SOURCE`, `LLM_FACT_MISMATCH`, `LLM_API_ERROR`, `OUTPUT_INVALID_ROW`, `DEST_AUTH_ERROR`, `DEST_API_ERROR`. Use exactly these names.

### Division of work: code vs. LLM

| Deterministic code does | The LLM does |
|---|---|
| IDs, URLs, dates, company, title, location: copied from the source | Find concrete facts and quote them |
| HTML removal, keyword filter, duplicate check, splitting into numbered sentences | Tag every sentence S / G / A and pick up to 3 telling sentences |
| Quote verification, tag counts, `facts_found`, `specificity_score`, `label` | Write a one-sentence English summary |
| Retries, writing to Sheets, evidence files | |

Never let the LLM produce a field that code can compute or copy.

## 4. Repository map

```
job-bland-o-meter/
├── agents.md              ← this file
├── CLAUDE.md              ← points Claude Code to this file
├── README.md              ← purpose, setup, run, file map
├── contracts.md           ← input, LLM and output contracts (source of truth)
├── docs/
│   ├── system-flow.md     ← diagram + trust boundaries
│   └── success-criteria.md
├── examples/
│   ├── input_valid.json   ← real Arbeitnow record
│   ├── input_invalid.json ← 3 invalid records with expected error codes
│   ├── llm_response.json  ← cleaned real LLM answer for input_valid.json (quotes and tags verified)
│   ├── llm_response_raw.json ← the raw answer it came from, with the 3 level-2 warnings
│   ├── output_record.json ← expected sheet row
│   ├── demo_postings.json ← 7 real postings for --demo
│   ├── replay/            ← recorded LLM answers for --demo (no key needed)
│   ├── labelled_10_source.json ← the 10 postings of the first hand check (development set)
│   └── blind_10_source.json ← 10 fresh postings for the blind specificity check (test set)
├── src/
│   ├── errors.py          ← IntegrationError: the only exception type, codes from contracts.md
│   ├── records.py         ← typed shapes: ValidatedJob, SheetRow (its field order = sheet columns)
│   ├── retry.py           ← shared retry helper (1 s, 2 s waits; 3 attempts; optional recover check)
│   ├── locations.py       ← location rule: Germany (country, states, cities) or remote
│   ├── source_client.py   ← Arbeitnow fetch, pagination, retry; --from-file
│   ├── input_validation.py ← record checks; HTML → text with one line per paragraph / list item
│   ├── sentences.py       ← split the text into numbered sentences (code decides the units, the LLM only tags them)
│   ├── llm_transform.py   ← the prompt + providers (OpenAI SDK, OpenRouter via the same SDK, Cohere HTTP, Replay for the demo)
│   ├── llm_validation.py  ← LLM answer checks: level 1 (unusable → retry once) and level 2 (remove fact)
│   ├── output_validation.py ← row check, right before every write
│   ├── scoring.py         ← tag counts, specificity_score, label, count_facts (code, not LLM)
│   ├── sheets_client.py   ← gspread client + mock CSV client, same interface; checks the sheet after a lost write
│   ├── evidence.py        ← writes runs/{run_id}/{job_id}.json + summary.json
│   ├── console.py         ← terminal output only: sections, ✓/✗ lines, colour on a real terminal (off with NO_COLOR)
│   └── integration.py     ← CLI entry point (--demo, --from-file, --destination, --provider, --dry-run)
├── scripts/
│   ├── check_connections.py ← Day 2: tests source + Sheets without the LLM
│   ├── raw_preview.py     ← Day 2: filtered jobs to a test tab, no LLM
│   ├── make_label_sheet.py ← 10 postings to a 'labels' tab for the blind hand check
│   └── evaluate_labels.py ← tool vs. my specificity labels on both sets → evidence/specificity_evaluation.md
├── tests/                 ← pytest; never call real APIs (fakes in tests/fakes.py)
├── evidence/              ← curated run evidence for submission (committed), incl. ranking_experiments.md
├── experiments/ranking/   ← scripts, labels and outputs of the ranking experiments (not part of the product)
├── web/                   ← the website (static, GitHub Pages): core.js ports the rules, app.js is the page; see web/README.md
├── presentation/        ← final talk: slides.pdf + speaker_notes.md (exported from the Claude Slides deck)
├── runs/                  ← every run's evidence (gitignored)
├── output/                ← mock sheet (gitignored)
├── pytest.ini
├── requirements.txt
└── .env.example
```

## 5. Commands

```bash
# setup (once)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then fill in values

# run
python -m src.integration --demo                    # no key: recorded answers → output/demo_sheet.csv
python -m src.integration --dry-run                 # fetch + validate + LLM, no write
python -m src.integration                           # full run, destination from .env
python -m src.integration --from-file examples/input_valid.json   # offline source
DESTINATION=mock python -m src.integration          # write to output/mock_sheet.csv

# test
pytest -q
python -m scripts.check_connections               # real connections, no LLM

# note: examples/input_valid.json is a London job, so the default Germany-or-remote
# rule skips it. Use --location-rule any with --from-file on that example.
```

## 6. Definition of done

A task is done only when all of these are true:

1. The behaviour matches [contracts.md](contracts.md) field for field.
2. `pytest -q` passes, and new behaviour has at least one test, including its failure path.
3. Tests make no real network calls (Arbeitnow, OpenAI, OpenRouter, Cohere, Google are faked or mocked).
4. Each rejection uses one of the error codes above, with a message that says which record and which field.
5. Nothing invalid can reach `sheets_client.append_row`: validation runs right before it.
6. The README commands still work.

Project-level done: all criteria in [docs/success-criteria.md](docs/success-criteria.md) are met.

## 7. Secrets

- All secrets are in `.env` (gitignored): `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `COHERE_API_KEY`, `GOOGLE_SERVICE_ACCOUNT_FILE` (path to the key file), `GOOGLE_SHEET_ID`.
- Never print, log, or save secrets in `runs/`, `evidence/`, test output or error messages.
- The service account key file lives **outside** the repository (e.g. `~/.config/job-bland-o-meter/sa.json`).
- `.env.example` lists the variable names with placeholder values only.
- If you find a secret in a tracked file, stop and tell me. Do not commit it.

## 8. Rules for changing files

- Keep the module boundaries from the repository map. One module = one responsibility.
- Plain Python 3.11+, small functions, type hints, standard library first. Allowed dependencies: `openai`, `python-dotenv`, `requests`, `beautifulsoup4`, `gspread`, `google-auth`, `pytest`. **Ask before adding any other dependency.**
- Don't change [contracts.md](contracts.md) without asking me. If the implementation shows that a contract is wrong, propose the change.
- Don't edit files in `examples/` except to replace the Day 1 examples with real generated results (Day 3).
- Don't touch anything outside this project folder.
- Do not commit or push unless I ask.
- Every prompt sent to the LLM lives in `llm_transform.py` as one named constant, so it can be reviewed in one place.

## 9. Out of scope (don't build these)

- Agents, agent loops, tool calling by the LLM, MCP, RAG, embeddings search, LangChain or similar frameworks.
- More than one LLM transformation per posting.
- Other sources (LinkedIn, Indeed, scraping) or other destinations (Slack, email, Notion).
- CV matching, "fit" ranking, auto-apply, contacting companies.
- A scheduler, notifications, database, multi-user support. The website in `web/` is a separate browser client
  (added 2026-12-17 at my request): it must not change `src/`, and it takes the prompt and constants from
  `web/data/prompt.json`, exported from `src/` by `python -m web.tools.export_from_python`.
- Letting the LLM compute scores, labels, dates or IDs.
