# Job Bland-o-Meter

**How much does a job ad actually tell you? This tool reads job ads and gives each one a label: `clear`, `some details` or `vague`.**

**Try it in your browser: [simondeichsel.github.io/job-bland-o-meter](https://simondeichsel.github.io/job-bland-o-meter/)**
Type a job field and a country, and it finds 10 current ads and labels them. To label, you need a free AI key from
Cohere (two minutes to get); without one you can still search and see sample results.

> 🚧 **Work in progress.** It works end to end, but I am still testing the best way to judge what counts as "specific" and how to check it.

---

# Part 1: For everyone

## What it does

Many job ads read alike: "fast-paced environment", "passion for innovation", "competitive salary". You only find
out after reading the whole ad, or after the first interview, whether it told you anything real.

The Job Bland-o-Meter reads each ad for you, sentence by sentence, and asks one question:
**does this sentence say something about the job that you could not have guessed from the company name and the job title?**
The more such sentences an ad has, the better its label.

It also picks out hard facts such as salary, remote work and who you report to, plus the 3 sentences that tell you the most.
Everything ends up in a spreadsheet, one row per ad, with a link to the original.

**Who it's for:** job seekers who want to know which ads are worth reading. It could also be useful to job boards
(such as StepStone) that want to help their users search faster.

## What the labels mean

| Label | Meaning |
|---|---|
| **clear** | The ad tells you a lot about the actual job. You can quickly decide yes or no. |
| **some details** | Some real information, mixed with a lot of standard phrases. |
| **vague** | Mostly standard phrases. You'll need research, a blind application or an interview before you know much. |

**Clear does not mean good.** A clear ad can describe a job you don't want at all. It just saves you time.
Whether a job is right for you is still your call.

## An example

These are real ads from the built-in demo:

| Label | Company | Job | One of the sentences that tells you the most |
|---|---|---|---|
| clear | Bowatt | Founding Product Manager | "You'll do it side by side with our founder and CEO, Steven Moore, who leads product at BoWatt himself." (Salary stated: €70,000 to €90,000) |
| clear | Bjak | Technical Product Lead, AI Stockbroking | "Building regulatory requirements into the product across KYC, transaction monitoring, limits, privacy and licensing." |
| some details | Geotab | Senior Product Manager, Vehicle Data | "You will need to work closely with UX designers, developers, data scientists, …" (mostly general duties) |
| vague | Numan | Senior Product Manager | "Reporting to VP, Product (Hybrid – 3 days a week)" (one of only 12 specific sentences out of 54) |

## How it keeps the AI honest

An AI (a large language model, like ChatGPT) does the reading. AIs can make things up, so ordinary code checks every answer:

- **Every quote must appear word for word in the original ad.** If the AI quotes something that isn't there, that fact is dropped.
- **Every fact must look like what it claims to be.** A salary needs a number *and* a pay word, so "a €50,000 marketing budget" can't pass as a salary.
- **The AI only marks sentences; it doesn't give the score.** Code counts the marks and calculates the label, the same way every time.

An ad is never hidden because of one bad answer, and no unchecked fact reaches the spreadsheet.

## How good is it?

I labelled 20 ads myself, before seeing what the tool said, and compared:

- The tool **ranks ads roughly the way I do**: on 10 fresh ads, its order from "most specific" to "least specific" matched mine well.
- The **exact label is often one step off** (for example "clear" where I said "some details").
- **The AI model matters.** A different model marks more sentences as specific, so all its scores come out higher.

So: a useful rough guide to which ads to read first, not a verdict. Details are in Part 2, under "Known limits".

## Try it yourself

**The quickest way: [open the website](https://simondeichsel.github.io/job-bland-o-meter/)**, pick a field and a country,
and click "Find 10 jobs". To get labels, click "Add an AI key", sign up at
[dashboard.cohere.com](https://dashboard.cohere.com/api-keys) and paste the free trial key. The key stays in your browser.

**Or run the original tool on your computer** (about 10 minutes, free, no account needed):

The demo runs on 7 real job ads with AI answers that were recorded earlier, so you need no AI key and pay nothing.

**1. Install Python** (once). Download it from [python.org/downloads](https://www.python.org/downloads/) and install it
(version 3.11 or newer). On Windows, tick **"Add python.exe to PATH"** during installation.

**2. Download this project.** On the project's GitHub page, click the green **Code** button, then **Download ZIP**,
and unzip it. (If you use git: `git clone https://github.com/simondeichsel/job-bland-o-meter.git`.)

**3. Open a terminal in that folder.** This is a window where you type commands.
- **Mac:** open the **Terminal** app, type `cd ` (with a space), drag the unzipped folder into the window, press Enter.
- **Windows:** open the unzipped folder, click the address bar, type `powershell`, press Enter.

**4. Copy these lines into the terminal**, one at a time, pressing Enter after each:

Mac:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m src.integration --demo
```

Windows:
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m src.integration --demo
```

The first lines set up a private space for the tool and install what it needs (about a minute). The last line runs the demo.
You'll see one line per ad with its label and score.

**5. Look at the result.** Open the file `output/demo_sheet.csv` in the project folder with Excel, Numbers or Google Sheets.

To run it on **today's** job ads instead, you need a key for an AI service (Cohere offers a free one). See Part 2.

---

# Part 2: For developers

```
Arbeitnow API  →  validate  →  split into sentences  →  LLM: tag sentences + quote facts  →  validate + score  →  Google Sheets
```

It builds on my Week 2 Day 5 project *Bland-o-Meter* (blandness as something you can measure, based on Adam Mastroianni's *The Decline of Deviance*).

## The output

One row per posting, 18 columns (see [contracts.md](contracts.md#3-output-contract)). The demo gives:

| Label | Score | Specific / generic sentences | Company | Job | Salary (quoted) | First telling sentence |
|---|---|---|---|---|---|---|
| clear | 49 | 26 / 22 | Bjak | Technical Product Lead - AI Stockbroking | – | BJAK is building a AI Stockbroking Superapp for Southeast Asia across payments, … |
| clear | 36 | 31 / 49 | Bowatt | Founding Product Manager | Salary: €70,000 to €90,000 per year, … | You'll do it side by side with our founder and CEO, … |
| some details | 26 | 15 / 38 | Geotab | Senior Product Manager, Vehicle Data | – | You will need to work closely with UX designers, developers, data scientists, … |
| vague | 20 | 12 / 42 | Numan | Senior Product Manager | – | Reporting to VP, Product (Hybrid – 3 days a week) |

**Score** = specific sentences / (specific + generic + 5) × 100. Admin sentences (headings, legal text, "how to apply") don't count.
The +5 keeps a very short posting from scoring high with a few specific lines. **clear** ≥ 35, **some details** 25–34, **vague** < 25.
**These thresholds belong to Cohere `command-a-03-2025`**: they were fitted on its scores. Other models score differently (gpt-5.5 scores higher), so with another model use the score for ranking and treat the label with care.
Every row links to the original posting and to an evidence file that shows exactly what the AI answered.

The real Google Sheet after a live run with Cohere (20 product jobs):

![Google Sheet jobs tab](evidence/google_sheet_jobs.png)

## Quick start: the demo

Needs Python 3.11 or newer (tested on 3.14).

```bash
git clone https://github.com/simondeichsel/job-bland-o-meter.git && cd job-bland-o-meter
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.integration --demo
```

The demo runs the real pipeline on 7 real postings from `examples/demo_postings.json`. Instead of calling an AI,
it replays answers that Cohere `command-a-03-2025` gave earlier (`examples/replay/`), the model the label thresholds were fitted on,
so it needs no key and costs nothing.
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
(or `LLM_PROVIDER` in `.env`). One run always uses one model, so scores in a run are comparable.
The run fetches about one week of postings from the free [Arbeitnow API](https://www.arbeitnow.com/blog/job-board-api),
keeps product management roles in Germany or remote (no student jobs), scores the newest 20 and writes them to
`output/mock_sheet.csv`.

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

## Division of work: code vs. AI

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
pytest -q             # 180 offline tests: no API is called, no key needed
node --test web/tests/core.test.mjs  # 26 tests: the website's rules give the same results as the Python code
git ls-files .env     # must print nothing: secrets are never committed
```

[evidence/](evidence/README.md) holds real runs: a 20-row run into Google Sheets, and each required failure case
(invalid input, wrong sheet ID, rejected AI key, duplicates).

## Known limits

- **The label is only partly confirmed.** Against my own blind labels ("how much does this posting tell me?"),
  Cohere gives the same label for 10 of 20 postings and is at most one step off for 17 of 20. The ranking matches well
  on the test set (Spearman 0.73) but not on the first set (−0.08), and the thresholds were fitted on these same
  20 postings with Cohere. gpt-5.5 keeps the ranking (blind Spearman 0.71) but tags more sentences as specific, so its
  scores are higher and only 6 of 20 labels match. **The thresholds belong to Cohere; with gpt-5.5 rank by score, don't trust
  the label.** A new blind set is needed.
  Details: [evidence/specificity_evaluation.md](evidence/specificity_evaluation.md)
  and the whole story: [evidence/ranking_experiments.md](evidence/ranking_experiments.md).
- **Long postings with a lot of generic text score low**, even with many specific sentences. That is on purpose: the
  score says how much of your reading time is useful. Where the line falls depends on the model: Vinted's marketplace
  posting got 13 specific / 41 generic from Cohere (vague) and 22 / 31 from gpt-5.5 (clear, 38).
- **Template ads with concrete numbers score high.** Ewor's founder-programme ads name funding and support in numbers,
  so they come out *clear*, although they say little about a job.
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
| [web/](web/README.md) | The website: the same rules in JavaScript, running in the browser, published with GitHub Pages |
| [evidence/](evidence/README.md) | Saved output of real runs, including failures |
| [presentation/](presentation/speaker_notes.md) | The final presentation: slides as PDF and every slide's speaker notes |

## Data source

Job data comes from the free public [Arbeitnow Job Board API](https://www.arbeitnow.com/blog/job-board-api). Each row in the sheet links back to the original posting on Arbeitnow.
