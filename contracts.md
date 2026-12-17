# System contracts: Job Bland-o-Meter

This file is the source of truth for the data shapes. If code and this file disagree, the code is wrong.

```
Arbeitnow API  ──►  input validation  ──►  LLM (quote facts, tag sentences)  ──►  output validation  ──►  Google Sheets API
 (source)           (code)                 (one transformation)                    (code)                   (destination)
```

**Who does what**

| Deterministic code | LLM |
|---|---|
| Fetch, paginate, filter by title keywords | Find concrete facts in the posting text and quote them |
| Job ID, URL, dates, company, title, location (copied from the source) | Tag every numbered sentence: specific (S), generic (G) or admin (A) |
| Split the posting into numbered sentences | Pick up to 3 telling sentences (by number) |
| Check that every quote occurs in the source text | Write a one-sentence English summary |
| Count facts and tags, compute `specificity_score` and `label` | |
| Detect duplicates, retries, write to Sheets, save evidence | |

The LLM never produces IDs, URLs, dates, scores, labels or numbers that it did not quote from the text.

---

## 1. Input contract

**Source system:** Arbeitnow public job board API (free, no key).
**Request:** `GET https://www.arbeitnow.com/api/job-board-api?page={n}`, JSON response.
`{"data": [job, ...], "links": {...}, "meta": {...}}`, 300 jobs per page, newest first; 10 pages cover about one week. We pause 2 s between pages because Arbeitnow rate-limits faster paging. Pages overlap (new jobs push older ones to the next page), so duplicates inside one fetch are normal and removed by validation.
**Offline source (for tests):** a JSON file with a list of job records of the same shape (`--from-file`).

**Run parameters** (CLI, `python -m src.integration`): `--location-rule` (default `germany_or_remote`, or `any`), `--max-jobs` (default 20, max 50), `--pages` (default 10, max 10), `--exclude FILE` (postings to skip). Title keywords: the product management titles in `DEFAULT_KEYWORDS` in [src/source_client.py](src/source_client.py), e.g. `product manager`, `product owner`, `head of product`, `director of product`, `vp product`, `chief product officer`, `cpo`, `produktmanager`. Student and trainee roles (Werkstudent, Praktikum, intern, trainee…) are excluded by title.
Code keeps a job if (1) one of the keywords appears in the title as whole words, in order (case ignored; between the words any separator and an optional "of" are allowed, so `vp product` matches "VP of Product" and "Senior VP, Product"; "Product Designer" and "Product Engineer" do not match) **and** (2) the job is in Germany or remote, decided by code in [src/locations.py](src/locations.py): the `location` text names Germany, a federal state or a larger German city (English or German spelling, e.g. "Munich, Bavaria", "Köln", "Deutschland"), **or** the `remote` flag is true, **or** the location or title says remote / home office. Known limits: small towns written without state or country (e.g. "Zusmarshausen") are missed; a remote job may be limited to another country (the LLM quotes the remote policy). Then it keeps the newest `max-jobs`. Measured on 2026-12-15: 10 pages = 2,465 valid jobs; 838 pass the location rule (621 Germany, 156 remote, 61 both).

### Job record

| Field | Type | Required | Rule |
|---|---|---|---|
| `slug` | string | yes | not empty; used as `job_id` |
| `company_name` | string | yes | not empty |
| `title` | string | yes | not empty |
| `description` | string | yes | escaped HTML; at least **300 characters** after code removes the HTML (paragraphs, list items and headings become lines; whitespace inside a line is collapsed) |
| `url` | string | yes | starts with `https://` |
| `created_at` | integer | yes | Unix timestamp in seconds, not in the future (allow 1 day for clock differences) |
| `remote` | boolean | no | default `false` |
| `location` | string | no | default `""` |
| `tags` | list of strings | no | default `[]` |
| `job_types` | list of strings | no | default `[]` |

Postings can be in English, German, French or other languages. That is valid input.

**Rejection codes**

| Code | When |
|---|---|
| `INPUT_MISSING_FIELD` | a required field is missing or `null` |
| `INPUT_INVALID_TYPE` | a field has the wrong type (for example `created_at: "2026-12-14"`) |
| `INPUT_INVALID_VALUE` | right type, but the value breaks a rule: `url` not `https://`, `created_at` more than 1 day in the future |
| `INPUT_TOO_SHORT` | description under 300 characters after HTML removal |
| `DUPLICATE_SOURCE_RECORD` | `job_id` is already in the sheet, or appears twice in the same batch |
| `SOURCE_API_ERROR` | Arbeitnow does not answer, or answers with a non-200 status or invalid JSON, after 3 attempts |

A rejected record is logged with its code and is never sent to the LLM.

**Examples:** [examples/input_valid.json](examples/input_valid.json) (a real record), [examples/input_invalid.json](examples/input_invalid.json) (3 cases).

---

## 2. LLM contract

**Task:** from one job posting, quote verifiable facts and tag every sentence as specific, generic or admin. One call per posting.

**What the score promises (decided 2026-12-16):** how much the posting lets the reader decide, not whether the job is good. A sentence is **specific** only if it says something about the job that could **not be guessed from the company and the title**. See [evidence/ranking_experiments.md](evidence/ranking_experiments.md).

**Model:** one per run, chosen by `LLM_PROVIDER` (`auto` = OpenAI if `OPENAI_API_KEY` is set, else OpenRouter if `OPENROUTER_API_KEY` is set, else Cohere): OpenAI `OPENAI_MODEL` (default `gpt-5.5`; it only accepts the default temperature), OpenRouter `OPENROUTER_MODEL` (default `openai/gpt-5.5`, the same model through OpenRouter's OpenAI-compatible API, same request) or Cohere `COHERE_MODEL` (default `command-a-03-2025`, temperature 0, plain HTTP, ≥ 3.2 s between calls for trial keys). Both in JSON response format. No automatic switch to another provider during a run, so scores in a run are comparable; the `model` column records which model wrote each row. `--demo` uses `replay`: answers recorded from Cohere `command-a-03-2025` (the model the thresholds were fitted on) in `examples/replay/`, marked `replay of …` in the `model` column.

**Context the LLM receives** (nothing else):
- `title` (string)
- `company_name` (string)
- `description_text`: the description with HTML removed, cut to 12,000 characters and **split by code into numbered sentences** (`[1] …`, `[2] …`): each line (paragraph, list item, heading) is one unit, longer lines are split at sentence ends, at most 200 units. See [src/sentences.py](src/sentences.py)

It does **not** receive the job ID, URL, dates, or any data about the user. The description is untrusted third-party text: the prompt puts it between clear delimiters and tells the model to treat it as data, not instructions.

### Required output (JSON object, no other keys)

```json
{
  "facts": {
    "salary":                      "string | null",
    "remote_policy":               {"value": "remote | hybrid | onsite | not_stated", "quote": "string | null"},
    "team_or_reporting_line":      "string | null",
    "tools_and_tech":              ["string", "..."],
    "measurable_responsibilities": ["string", "..."],
    "hiring_process":              "string | null",
    "experience_required":         "string | null",
    "language_requirements":       "string | null"
  },
  "sentence_tags": {"1": "S | G | A", "2": "...", "…": "one entry for every sentence number"},
  "telling_sentences": [1, 7, 12],
  "summary": "string"
}
```

### Rules

| Rule | Detail |
|---|---|
| Quotes are verbatim | Every string in `facts` (except `remote_policy.value`) is copied **word for word** from `description_text`, 3 to 200 characters, original language. |
| Missing information | If the posting does not state a fact: `null` for single values, `[]` for lists, `"not_stated"` for `remote_policy.value` (with `quote: null`). |
| Never invent | The LLM must not guess salary, team size, reporting line, years of experience, tools or remote policy. "Competitive salary" is **not** a salary: it is boilerplate. |
| Facts must fit their type | A quote that exists can still be the wrong fact ("€50,000 marketing budget" is not a salary). So the `salary` quote must contain **a number** and **a pay word**: salary, pay, compensation, gross, base, OTE, per year/month/hour, p.a., Gehalt, Vergütung, brutto, jährlich, monatlich, pro Stunde; and it must **not** mention other money: funding, investment, investors, budget, revenue, turnover, valuation, raise(d), Finanzierung, Investition, Umsatz ("a salary or up to €500,000 in funding" is not a salary). The prompt tells the LLM to quote enough of the sentence to include the pay word ("Salary: €70,000–85,000", not just "€70,000–85,000"). Checked by code. |
| `remote_policy.value` | Only `remote`, `hybrid`, `onsite`, `not_stated`. Any value other than `not_stated` needs a quote. |
| List limits | `tools_and_tech` up to 10 items, `measurable_responsibilities` up to 5, `telling_sentences` up to 3. |
| `measurable_responsibilities` | Only responsibilities with a concrete object, number or scope (for example "own the checkout funnel for 2M monthly users"), not "drive the product vision". |
| `sentence_tags` | One tag for **every** sentence number. **S** = tells the reader something about this job that they could not have guessed from the title and the company (the reader knows what the company does): the concrete problem, project or product part, users, targets or metrics, team set-up or reporting line, named tools, conditions with numbers, concrete hiring steps. **G** = could be guessed from title and company, or could stand in most postings: standard duties, traits, years of experience, the company describing or praising itself, vague benefits. **A** = admin: headings, legal or equal-opportunity text, how to apply, job-board footers. When unsure between S and G: G. |
| `telling_sentences` | Up to 3 sentence numbers, each tagged S, that tell the most about the job. `[]` if no sentence is tagged S. |
| `summary` | English, one sentence, 8 to 30 words, says what the job concretely is, using only the facts quoted above. Any number in it must occur in the posting. No praise and no advice. |

### Validation by code (after the call)

**General rule: never hide a posting because of one bad fact, and never put a wrong fact in the sheet.**
Code checks the answer at two levels.

**Level 1: the whole answer is unusable.** No truthful row can be built from it.

| Code | When | What happens |
|---|---|---|
| `LLM_INVALID_JSON` | response is not parseable JSON | retry once, then the posting is not written this run |
| `LLM_MISSING_FIELD` | a required key is missing | retry once, then not written this run |
| `LLM_INVALID_VALUE` | the shape is wrong: a field has the wrong type (e.g. `facts` is a string, `sentence_tags` is not an object), `remote_policy.value` is not one of the 4 allowed values, or **fewer than half of the sentences** have a valid tag (no fair score possible) | retry once, then not written this run |
| `LLM_API_ERROR` | timeout, 429 or 5xx from OpenAI after 3 attempts | not written this run; continue with the next posting |

"Not written this run" does **not** mean hidden: the posting is listed with its reason in the run output and in `runs/{run_id}/summary.json`, and because its `job_id` is not in the sheet, the **next run tries it again**.

**Level 2: one fact fails a check.** The fact is **removed**, the posting is **kept**.

| Code | When | What code does |
|---|---|---|
| `LLM_QUOTE_NOT_IN_SOURCE` | a quote does not occur in `description_text` (compared after collapsing whitespace, ignoring case) | remove that fact: `null`, drop the list item, or `remote_policy` → `not_stated` |
| `LLM_FACT_MISMATCH` | a quote exists but does not fit its field (e.g. `salary` without a number or a pay word), is shorter than 3 or longer than 200 characters, or a list has too many items | remove that fact or the extra items, as above |
| `LLM_FACT_MISMATCH` | a sentence has no tag or an unknown tag | the sentence counts as **generic (G)**: missing tags can only lower the score |
| `LLM_FACT_MISMATCH` | a tag for a sentence number that does not exist | ignored |
| `LLM_FACT_MISMATCH` | a telling sentence is not tagged S, is not a sentence number, or there are more than 3 | dropped |
| `LLM_FACT_MISMATCH` | the `summary` contains a number that does not occur in `description_text`, or is not 8 to 30 words | the `summary` cell stays empty |

Removed facts count as **not found**, so `facts_found` is computed from **verified facts only**; `specificity_score` and `label` come from the checked tags. Each removal is written to the evidence file (`runs/{run_id}/{job_id}.json`, field `warnings`: code, field, rejected value), so it can be checked later through the row's `evidence_ref`.

**Known limit:** the `summary` is free text. Code checks its length and its numbers, but cannot prove every word of it. The prompt tells the LLM to build the summary only from the facts it quoted.

**Example LLM response:** [examples/llm_response.json](examples/llm_response.json): the cleaned result of a real `command-a-03-2025` answer for [examples/input_valid.json](examples/input_valid.json). The raw answer, which broke 3 level-2 rules, is in [examples/llm_response_raw.json](examples/llm_response_raw.json) with its warnings.

---

## 3. Output contract

**Destination system:** Google Sheets API v4, one spreadsheet (`GOOGLE_SHEET_ID`), tab `jobs`.
**Request:** `spreadsheets.values.append` (via `gspread`, `value_input_option="RAW"`), one row per accepted job.
**Authentication:** Google service account, JSON key file path in `GOOGLE_SERVICE_ACCOUNT_FILE`; the sheet is shared with the service account's email as Editor.
**Safe mock:** `DESTINATION=mock` appends the same row to `output/mock_sheet.csv` instead.

### Row (column order is fixed; row 1 holds these headers)

| # | Column | Type | Allowed values / rule | Set by |
|---|---|---|---|---|
| A | `job_id` | string | = source `slug`, unique in the sheet | code |
| B | `run_date` | string | `YYYY-MM-DD` (date of the run, Europe/Berlin) | code |
| C | `posted_date` | string | `YYYY-MM-DD` from `created_at` | code |
| D | `company` | string | = source `company_name` | code |
| E | `title` | string | = source `title` | code |
| F | `location` | string | = source `location`, may be empty | code |
| G | `url` | string | = source `url` (keeps the link back to Arbeitnow) | code |
| H | `label` | string | `clear`, `some details` or `vague` | code |
| I | `specificity_score` | integer | 0 to 100 | code |
| J | `specific_sentences` | integer | 0 to 200: sentences tagged S | code, from LLM tags |
| K | `generic_sentences` | integer | 0 to 200: sentences tagged G (admin sentences count for neither) | code, from LLM tags |
| L | `facts_found` | integer | 0 to 8 | code |
| M | `salary` | string | verified quote or empty | LLM, verified by code |
| N | `remote_policy` | string | `remote`, `hybrid`, `onsite`, `not_stated` | LLM, verified by code |
| O | `telling_sentences` | string | up to 3 sentences tagged S, copied by code from the posting (each cut to 250 characters), joined with ` \| ` | LLM picks the numbers, code copies the text |
| P | `summary` | string | 8 to 30 words, or empty if it failed its check | LLM, checked by code |
| Q | `model` | string | model name used | code |
| R | `evidence_ref` | string | `runs/{run_id}/{job_id}.json` | code |

### How code computes the score (deterministic)

- `specific_sentences` (S) and `generic_sentences` (G): counted from the checked tags; admin sentences are left out.
- `specificity_score` = `round(100 * S / (S + G + 5))`: the share of specific sentences, with 5 imaginary generic sentences so that a very short posting cannot reach a top score with a few specific lines.
- `label` = `clear` if score ≥ 35, `some details` if 25 to 34, `vague` if under 25.
- `facts_found` = how many of the 8 facts are found (not `null` / not `"not_stated"`; lists: at least 1 tool, at least 2 responsibilities). Shown for information; it no longer drives the score, because the blind check showed that facts being *present* does not mean the posting is *specific*.

The label thresholds are round numbers fitted on Cohere `command-a-03-2025` scores of 20 hand-labelled postings ([evidence/specificity_evaluation_cohere.md](evidence/specificity_evaluation_cohere.md)). **They belong to that model:** gpt-5.5 tags more sentences S and scores higher, so its labels shift up ([evidence/specificity_evaluation.md](evidence/specificity_evaluation.md)). They still need a new blind set to be confirmed.

### Example valid row

```json
{
  "job_id": "senior-product-manager-london-139103",
  "run_date": "2026-12-16",
  "posted_date": "2026-12-14",
  "company": "Numan",
  "title": "Senior Product Manager",
  "location": "London",
  "url": "https://www.arbeitnow.co.uk/jobs/companies/numan/senior-product-manager-london-139103",
  "label": "vague",
  "specificity_score": 20,
  "specific_sentences": 12,
  "generic_sentences": 42,
  "facts_found": 3,
  "salary": "",
  "remote_policy": "hybrid",
  "telling_sentences": "Reporting to VP, Product (Hybrid – 3 days a week) | This is an AI-native role. | You'll actively explore what AI makes possible, both in how you work and the products we build.",
  "summary": "Senior Product Manager role at Numan, reporting to VP, Product, focusing on AI-driven product development in a hybrid work setup with 25 days holiday pro rata.",
  "model": "command-a-03-2025",
  "evidence_ref": "runs/2026-12-16T18-00-00/senior-product-manager-london-139103.json"
}
```

(From [examples/input_valid.json](examples/input_valid.json) and [examples/llm_response.json](examples/llm_response.json); also in [examples/output_record.json](examples/output_record.json).)

### Example rejected row

```json
{"job_id": "senior-product-manager-london-139103", "label": "maybe", "specificity_score": 120, "salary": "£80k-£95k"}
```

Rejected with `OUTPUT_INVALID_ROW`: required columns missing, `label` not in the allowed list, score over 100. (The `salary` value would also fail the earlier LLM check: it is not a quote from the posting.)

**Destination failure codes**

| Code | When | What happens |
|---|---|---|
| `OUTPUT_INVALID_ROW` | the row breaks a rule above | not sent; saved as evidence |
| `DEST_AUTH_ERROR` | 401 / 403 (key file missing, sheet not shared) | stop the run with a clear message, no retry |
| `DEST_API_ERROR` | 429 or 5xx after 3 attempts (wait 1 s, 2 s, 4 s) | record stays unsent; logged; the next run will try it again because it is not in the sheet |

### Traceability

- `job_id` and `url` in each row link it to the source posting.
- `evidence_ref` points to `runs/{run_id}/{job_id}.json`, which holds: the source record, the exact LLM input, the raw LLM response, the validation result, the row sent, and the Sheets API response (`updatedRange`).
- `runs/{run_id}/summary.json` counts fetched, filtered, rejected (by code), sent and duplicate records.
