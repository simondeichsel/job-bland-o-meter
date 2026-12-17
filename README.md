# Job Bland-o-Meter

**Fetches job postings and tells you how much each one will tell you: `clear`, `some details` or `vague`, in a Google Sheet.**

Most job postings are mostly boilerplate: "fast-paced environment", "passion for innovation", "competitive salary". This tool reads each posting first. It splits the posting into sentences and lets an AI mark each one: does it say something about **this job** that you could **not have guessed from the company and the title**? Code counts the answers and gives the score. It also quotes the hard facts (salary, remote policy, reporting line, hiring process, tools…) and shows the 3 most telling sentences.

**What the label means:** *clear* is not the same as *good*. A clear posting lets you decide quickly, yes or no. A vague one costs you time before you know anything: research, a blind application, or a first interview. Whether a job is good for you is still your call.

Two checks in plain code keep the AI honest:
- **Every quote must appear word for word in the original posting**, so the AI can't invent a fact.
- **Every fact must look like what it claims to be.** A salary quote needs a number *and* a pay word, so "€50,000 marketing budget" can't pass as a salary.

It builds on my Week 2 Day 5 project *Bland-o-Meter* (blandness as something you can measure, based on Adam Mastroianni's *The Decline of Deviance*).

```
Arbeitnow API  →  validate  →  split into sentences  →  LLM: tag sentences + quote facts  →  validate + score  →  Google Sheets
```

## What you get

One row per job posting, in a Google Sheet or a CSV file. This is the result of the built-in demo:

| Label | Score | Specific / generic sentences | Company | Job | Salary (quoted) | Most telling sentence |
|---|---|---|---|---|---|---|
| clear | 47 | 26 / 24 | Bjak | Technical Product Lead - AI Stockbroking | – | BJAK is building a AI Stockbroking Superapp for Southeast Asia across payments, … |
| clear | 36 | 31 / 49 | Bowatt | Founding Product Manager | Salary: €70,000 to €90,000 per year, … | You'll do it side by side with our founder and CEO, … |
| some details | 27 | 15 / 35 | Numan | Senior Product Manager | – | Reporting to VP, Product (Hybrid – 3 days a week) |
| some details | 25 | 13 / 35 | Geotab | Senior Product Manager, Vehicle Data | – | As a Senior Product Manager your key area of responsibility will be understanding the infrastructure … |

**Score** = specific sentences / (specific + generic + 5) × 100. Headings, legal text and "how to apply" don't count.
The +5 keeps a very short posting from scoring high with a few specific lines. **clear** ≥ 35, **some details** 25–34, **vague** < 25.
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
it replays answers that `gpt-5.5` (via OpenRouter) gave earlier (`examples/replay/`), so it needs no key and costs nothing.
The result is in `output/demo_sheet.csv`.

## Run it on today's job postings (needs one AI key)

```bash
cp .env.example .env    # then put ONE key into .env
python -m src.integration
```

- **OpenAI:** set `OPENAI_API_KEY` (paid). Default model `gpt-5.5`.
- **OpenRouter:** set `OPENROUTER_API_KEY` (paid, one key for many models). Default model `openai/gpt-5.5`, the same
  model as above, so results are comparable with OpenAI runs. Uses the same `openai` library, only the address differs.
- **Cohere:** set `COHERE_API_KEY`. A [free trial key](https://dashboard.cohere.com/api-keys) works
  (20 calls per minute, 1,000 per month), so a 20-posting run takes about 1–2 minutes.

With several keys set, `auto` picks OpenAI, then OpenRouter, then Cohere; force one with `--provider openrouter`
(or `LLM_PROVIDER` in `.env`). One run always uses one model, so scores in
a run are comparable. The run fetches about one week of postings from the free
[Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api), keeps product management roles in Germany or remote
(no student jobs), scores the newest 20 and writes them to `output/mock_sheet.csv`.

## Write to Google Sheets (optional, about 15 minutes once)

1. In the [Google Cloud console](https://console.cloud.google.com), create a project and enable the **Google Sheets API**.
2. Create a **service account** (no roles needed). In its **Keys** tab: *Add key → Create new key → JSON*. A file downloads.
3. Move that file **outside this folder**, e.g. `~/.config/job-bland-o-meter/sa.json`. It is a password: never commit it.
4. Create a Google Sheet with a tab named `jobs`. Put the 18 column names from [contracts.md](contracts.md#3-output-contract) in row 1.
5. Share the sheet with the service account's email address as **Editor**.
6. In `.env`, set `GOOGLE_SERVICE_ACCOUNT_FILE` (the path from step 3), `GOOGLE_SHEET_ID` (the long ID in the sheet's URL) and `DESTINATION=sheets`.

```bash
python -m scripts.check_connections    # checks Arbeitnow + your sheet, without the AI
python -m src.integration              # now writes to the 'jobs' tab
```

## How it keeps the AI honest

The AI does **one** call per posting, with narrow decisions only. Everything else is plain code.

| Code does | The AI does |
|---|---|
| fetch, validate, filter, remove duplicates | quote concrete facts from the posting |
| split the posting into numbered sentences | tag every sentence: specific (S), generic (G) or admin (A) |
| check every quote **word for word** against the posting | name up to 3 telling sentences, by number |
| check each fact fits its field (a salary needs a number **and** a pay word, and no word like "funding") | write a one-sentence summary |
| count the tags, compute score and label; a missing tag counts as generic | |
| copy the telling sentences from the posting itself | |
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
| `--provider auto` / `openai` / `openrouter` / `cohere` | which AI (default `auto`: OpenAI, else OpenRouter, else Cohere, by which key is set) |
| `--max-jobs 20` · `--pages 10` | how many postings to score · how many API pages (300 each) to read |
| `--location-rule any` | drop the Germany-or-remote filter |
| `--from-file FILE` | read postings from a JSON file instead of the API |
| `--dry-run` | do everything except writing |
| `--from-file examples/input_invalid.json --location-rule any` | see the input checks reject 3 broken records |

## Tests and evidence

```bash
pytest -q             # 160+ offline tests: no API is called, no key needed
git ls-files .env     # must print nothing: secrets are never committed
```

[evidence/](evidence/README.md) holds real runs: a 20-row run into Google Sheets, and each required failure case
(invalid input, wrong sheet ID, rejected AI key, duplicates).

## Known limits

- **The label is only partly confirmed.** Against my own blind labels ("how much does this posting tell me?"),
  Cohere gives the same label for 10 of 20 postings and is at most one step off for 17 of 20. The ranking matches well
  on the test set (Spearman 0.73) but not on the first set (−0.08), and the thresholds were fitted on these same
  20 postings with Cohere. gpt-5.5 keeps the ranking (blind Spearman 0.71) but tags more sentences as specific, so its
  scores are higher and only 6 of 20 labels match. **The thresholds depend on the model.** A new blind set is needed. Details: [evidence/specificity_evaluation.md](evidence/specificity_evaluation.md)
  and the whole story: [evidence/ranking_experiments.md](evidence/ranking_experiments.md).
- **Long postings with a lot of generic text score low**, even with many specific sentences. That is on purpose: the
  score says how much of your reading time is useful. Where the line falls depends on the model: Vinted's marketplace
  posting got 13 specific / 41 generic from Cohere (vague) and 22 / 31 from gpt-5.5 (clear, 38).
- **Template ads with concrete numbers score high.** Ewor's founder-programme ads name funding and support in numbers, so they come out *clear*,
  although they say little about a job.
- **The AI is not fully consistent.** Two nearly identical postings can get a few different tags. Code makes each
  answer safe, not identical. Cohere is less precise than gpt-5.5 (more facts removed by the checks).
- **The summary is free text.** Code checks its length and that its numbers appear in the posting, nothing more.
- **Location rule:** small German towns written without a state or country (e.g. "Türkheim") are missed.
- The first version counted facts that are *present* (8 facts → score) and matched my labels on only 1 of 10
  postings; see [evidence/labels_evaluation.md](evidence/labels_evaluation.md). No salary was ever written wrongly
  to the sheet; one funding amount that slipped through a dry run led to the new "funding" check.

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
