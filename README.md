# Job Bland-o-Meter

**Fetches job postings, finds the ones that say something concrete, and puts them in a Google Sheet as `read / skim / skip`.**

Most job postings are mostly boilerplate: "fast-paced environment", "passion for innovation", "competitive salary". This tool reads each posting first. It quotes the concrete facts (salary, reporting line, hiring process, tools, years of experience…) and the boilerplate phrases, and scores how specific the posting is.

Two checks in plain code keep the AI honest:
- **Every quote must appear word for word in the original posting**, so the AI can't invent a fact.
- **Every fact must look like what it claims to be.** A salary quote needs a number *and* a pay word, so "€50,000 marketing budget" can't pass as a salary.

It builds on my Week 2 Day 5 project *Bland-o-Meter* (blandness as something you can measure, based on Adam Mastroianni's *The Decline of Deviance*).

```
Arbeitnow API  →  validate  →  LLM: extract facts + boilerplate  →  validate + score  →  Google Sheets
```

## What you get

One row per job posting, in a Google Sheet or a CSV file. This is the result of the built-in demo:

| Label | Score | Company | Job | Salary (quoted) | Boilerplate (quoted) |
|---|---|---|---|---|---|
| read | 100 | Bowatt | Founding Product Manager | Salary: €70,000 to €90,000 per year… | A fast-paced environment… |
| read | 75 | Vinteden | Product Manager, Marketplace | The annual gross salary range… | drive real impact |
| read | 50 | Numan | Senior Product Manager | – | cutting-edge platform |
| skim | 38 | Ewor | MedTech Co-Founder / Head of Product | – | ambitious entrepreneurs |

The score is the share of 8 concrete facts a posting states (salary, remote policy, team or reporting line, tools,
specific responsibilities, hiring process, experience, languages): **read** ≥ 50, **skim** 25–49, **skip** < 25.
Every row links to the original posting and to an evidence file that shows exactly what the AI answered.

## Quick start: the demo, no API key needed (about 1 minute)

Needs Python 3.11 or newer (tested on 3.14).

```bash
git clone https://github.com/simondeichsel/job-bland-o-meter.git && cd job-bland-o-meter
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.integration --demo
```

The demo runs the real pipeline on 7 real postings from `examples/demo_postings.json`. Instead of calling an AI,
it replays answers that `gpt-5.5` gave earlier (`examples/replay/`), so it needs no key and costs nothing.
The result is in `output/demo_sheet.csv`.

## Run it on today's job postings (needs one AI key)

```bash
cp .env.example .env    # then put ONE key into .env
python -m src.integration
```

- **OpenAI:** set `OPENAI_API_KEY` (paid). Default model `gpt-5.5`.
- **Cohere:** set `COHERE_API_KEY`. A [free trial key](https://dashboard.cohere.com/api-keys) works
  (20 calls per minute, 1,000 per month), so a 20-posting run takes about 1–2 minutes.

With both keys set, OpenAI is used; force one with `--provider cohere`. One run always uses one model, so scores in
a run are comparable. The run fetches about one week of postings from the free
[Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api), keeps product management roles in Germany or remote
(no student jobs), scores the newest 20 and writes them to `output/mock_sheet.csv`.

## Write to Google Sheets (optional, about 15 minutes once)

1. In the [Google Cloud console](https://console.cloud.google.com), create a project and enable the **Google Sheets API**.
2. Create a **service account** (no roles needed). In its **Keys** tab: *Add key → Create new key → JSON*. A file downloads.
3. Move that file **outside this folder**, e.g. `~/.config/job-bland-o-meter/sa.json`. It is a password: never commit it.
4. Create a Google Sheet with a tab named `jobs`. Put the 17 column names from [contracts.md](contracts.md#3-output-contract) in row 1.
5. Share the sheet with the service account's email address as **Editor**.
6. In `.env`, set `GOOGLE_SERVICE_ACCOUNT_FILE` (the path from step 3), `GOOGLE_SHEET_ID` (the long ID in the sheet's URL) and `DESTINATION=sheets`.

```bash
python -m scripts.check_connections    # checks Arbeitnow + your sheet, without the AI
python -m src.integration              # now writes to the 'jobs' tab
```

## How it keeps the AI honest

The AI does **one** job: quote facts and boilerplate from a posting. Everything else is plain code.

| Code does | The AI does |
|---|---|
| fetch, validate, filter, remove duplicates | quote concrete facts from the posting |
| check every quote **word for word** against the posting | quote generic boilerplate phrases |
| check each fact fits its field (a salary needs a number **and** a pay word) | write a one-sentence summary |
| compute score and label from **verified facts only** | |
| write the row, retry safely, save evidence | |

**General rule:** a posting is never hidden because of one bad fact, and no wrong fact reaches the sheet.
A fact that fails a check is removed (and logged); an answer that is unusable as a whole (not JSON, missing keys)
gets one retry, and otherwise the posting is listed as not written and tried again on the next run.
Details: [contracts.md](contracts.md), trust boundaries: [docs/system-flow.md](docs/system-flow.md).

## Options

| Command | What it does |
|---|---|
| `python -m src.integration --demo` | demo without key (recorded answers, CSV) |
| `--destination mock` / `sheets` | CSV file or Google Sheets (default: `DESTINATION` in `.env`, else `mock`) |
| `--provider auto` / `openai` / `cohere` | which AI (default `auto`: OpenAI if its key is set, else Cohere) |
| `--max-jobs 20` · `--pages 10` | how many postings to score · how many API pages (300 each) to read |
| `--location-rule any` | drop the Germany-or-remote filter |
| `--from-file FILE` | read postings from a JSON file instead of the API |
| `--dry-run` | do everything except writing |
| `--from-file examples/input_invalid.json --location-rule any` | see the input checks reject 3 broken records |

## Tests and evidence

```bash
pytest -q             # 150+ offline tests: no API is called, no key needed
git ls-files .env     # must print nothing: secrets are never committed
```

[evidence/](evidence/README.md) holds real runs: a 20-row run into Google Sheets, and each required failure case
(invalid input, wrong sheet ID, rejected AI key, duplicates).

## Known limits

- **The AI is not fully consistent.** Two postings with 99 % identical text (Ewor's template ads) scored 38 and 50:
  the model quoted the required experience in one and missed it in the other. Code makes each answer safe, not identical.
- **Cohere quotes less precisely than gpt-5.5.** More of its facts are removed by the checks (too long, not verbatim).
- **The summary is free text.** Code checks its length and that its numbers appear in the posting, nothing more.
- **Location rule:** small German towns written without a state or country (e.g. "Türkheim") are missed.
- **The score is too generous.** In a blind check against my own labels for 10 postings it matched only 1 of 10
  (it said *read* for all). It counts facts that are *present*, not facts that are *specific*.
  Details: [evidence/labels_evaluation.md](evidence/labels_evaluation.md). No salary was invented.

## Documents

| File | What it contains |
|---|---|
| [contracts.md](contracts.md) | Input, AI and output contracts, with error codes and examples |
| [agents.md](agents.md) | Instructions for the coding agent: scope, rules, definition of done |
| [docs/system-flow.md](docs/system-flow.md) | Flow diagram and trust boundaries |
| [docs/success-criteria.md](docs/success-criteria.md) | Measurable success criteria and scope limits |
| [examples/](examples/) | Valid and invalid input, AI answers, sheet rows, demo postings |
| [src/](src/) | The integration: source, validation, AI step, answer checks, scoring, Sheets/CSV, evidence |
| [evidence/](evidence/README.md) | Saved output of real runs, including failures |

## Data source

Job data comes from the free public [Arbeitnow Job Board API](https://www.arbeitnow.com/blog/job-board-api). Each row in the sheet links back to the original posting on Arbeitnow.
