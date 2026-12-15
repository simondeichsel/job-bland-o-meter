# Job Bland-o-Meter

**Fetches job postings, finds the ones that say something concrete, and puts them in a Google Sheet as `read / skim / skip`.**

Most job postings contain boilerplate like "fast-paced environment", "passion for innovation" and "competitive salary". The tool will extract concrete facts (salary, reporting line, hiring process, tools, years of experience…) and boilerplate phrases, then score how specific the posting is. Checking quotes against the original posting verifies the wording. A separate check is needed to catch a real number used in the wrong context, such as a marketing budget mistaken for a salary.

It builds on my Week 2 Day 5 project *Bland-o-Meter* (blandness as something you can measure, based on Adam Mastroianni's *The Decline of Deviance*).

```
Arbeitnow API  →  validate  →  LLM: extract facts + boilerplate  →  validate + score  →  Google Sheets
```

> **Status: Day 2 of 5.** Both systems are connected and tested without the LLM. The AI step comes on Day 3.

## Documents

| File | What it contains |
|---|---|
| [contracts.md](contracts.md) | Input, LLM and output contracts, with error codes and examples |
| [agents.md](agents.md) | Instructions for the coding agent: scope, rules, definition of done |
| [docs/system-flow.md](docs/system-flow.md) | Flow diagram and trust boundaries |
| [docs/success-criteria.md](docs/success-criteria.md) | Measurable success criteria and scope limits |
| [examples/](examples/) | Valid and invalid input, expected LLM response, expected sheet row |
| [src/](src/) | Source client, typed records, input and row validation, scoring rules and Sheets client |
| [evidence/](evidence/) | Saved output of real runs, including failures |

## Setup

You need Python 3.11 or newer, an OpenAI API key, and a Google account.

**1. Install**
```bash
git clone https://github.com/simondeichsel/job-bland-o-meter.git && cd job-bland-o-meter
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

**2. Google Sheet** (about 15 minutes, once)
1. In the [Google Cloud console](https://console.cloud.google.com), create a project and enable the **Google Sheets API**.
2. Create a **service account** (no roles needed). In its **Keys** tab: *Add key → Create new key → JSON*. A file downloads.
3. Move that file **outside this folder**, e.g. `~/.config/job-bland-o-meter/sa.json`. It is a password: never commit it.
4. Create a Google Sheet with a tab named `jobs`. Put the 17 column names from [contracts.md](contracts.md#3-output-contract) in row 1.
5. Share the sheet with the service account's email address as **Editor**.
6. In `.env`, set `GOOGLE_SERVICE_ACCOUNT_FILE` (the path from step 3) and `GOOGLE_SHEET_ID` (the long ID in the sheet's URL).

**3. Check that it works**
```bash
pytest -q                              # offline tests, no API is called
python -m scripts.check_connections    # real check of Arbeitnow + your sheet, without the LLM
```
The check ends with `RESULT source=OK destination=OK`. It writes one test row to a separate `connection_test` tab, never to `jobs`.

## Try the London example offline

After installing the dependencies, run this check without credentials.

```bash
python -m pytest -q tests/test_source_client.py::test_london_example_location_filter
```

The sample posting in `examples/input_valid.json` has a London location and `remote: false`. The default Germany-or-remote filter skips it. The test also runs with `location_rule=None` to include it. For the planned Day 3 CLI, use `--location-rule any` with this file.

## Data source

Job data comes from the free public [Arbeitnow Job Board API](https://www.arbeitnow.com/blog/job-board-api). Each row in the sheet links back to the original posting on Arbeitnow.
