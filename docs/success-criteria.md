# Success criteria and scope limits

## The real problem

I am looking for product and AI consulting roles. Most postings are boilerplate ("fast-paced environment", "passion for innovation"), so I read 30 postings to find the 3 that say something concrete: salary, reporting line, hiring process, tools. The tool reads them first and puts one row per posting in a Google Sheet, sorted into `read / skim / skip`. It shows the concrete facts it found and the boilerplate it skipped.

This uses the idea from my Week 2 Day 5 project (*Bland-o-Meter*, after Adam Mastroianni's *The Decline of Deviance*): blandness is measurable, and every claim must be checked against the source word for word.

## Measurable success criteria

| # | Criterion | Target | How it is measured |
|---|---|---|---|
| S1 | Happy path works end to end | 1 command fetches, filters, transforms and appends **20 postings** to the sheet | Demo run + `runs/{run_id}/summary.json` |
| S2 | No invalid row reaches the sheet | **0** rows that break the output contract | Tests feed broken LLM output and broken rows; the mock sheet stays unchanged |
| S3 | No invented facts, no hidden postings | **100 %** of quotes in the sheet appear word for word in the source posting; a posting with one bad fact is still written, without that fact | Checked by code on every record; tests feed a made-up quote and a "€2M funding" salary |
| S4 | No invented salary | **0** salaries in the sheet for postings that don't state one | Hand check of 20 labelled postings (`tests/data/labelled_20.json`) |
| S5 | Fact extraction is useful | The LLM matches my hand labels on **≥ 80 %** of the 8 facts × 20 postings | Day 4 evaluation script |
| S6 | Labels are useful | `read / skim / skip` matches my own judgment on **≥ 14 of 20** postings | Same 20 postings, labelled by me before I see the tool's labels |
| S7 | Idempotent | A second run over the same postings adds **0** new rows | Run twice, compare row count |
| S8 | Failure handling | All **6 required failure cases** have a test and saved error evidence | `pytest` + `evidence/` folder |
| S9 | Reproducible | Someone else can run it from a clean clone with the README in **≤ 15 minutes** (Google service account setup included) | Fresh venv on Day 5 |
| S10 | Cost and time are bounded | ≤ 50 LLM calls per run; a 20-posting run finishes in **≤ 3 minutes**; token usage is logged | `summary.json` |

The required failure cases are: missing required input field, invalid input type, LLM response that is not JSON, LLM response with a missing field, destination API failure, and duplicate source record.

## Scope limits

**In scope (this week)**
- One source (Arbeitnow API), one destination (Google Sheets), one LLM transformation.
- A command-line tool run by hand; no scheduler.
- Postings in any language; quotes stay in the original language, the summary is in English.
- A mock destination (`output/mock_sheet.csv`) so tests never touch the real sheet.

**Out of scope (this week)**
- Agents, MCP, RAG, LangChain or any agent framework.
- Matching postings to my CV, or ranking by "fit".
- Applying to jobs, or contacting companies.
- Other job boards, LinkedIn scraping, or any login-protected source.
- A web UI, a scheduler, notifications, or multiple users.
- The Week 2 embedding "AI default" score (a possible extension after the required path works).
