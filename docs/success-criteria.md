# Success criteria and scope limits

## The real problem

I am looking for product and AI consulting roles. Most postings are boilerplate ("fast-paced environment", "passion for innovation"), so I read 30 postings to find the 3 that say something concrete: salary, reporting line, hiring process, tools. The tool reads them first and puts one row per posting in a Google Sheet, labelled `clear / some details / vague`: how much the posting lets me decide, not whether the job is good. It shows the concrete facts it found and the most telling sentences.

This uses the idea from my Week 2 Day 5 project (*Bland-o-Meter*, after Adam Mastroianni's *The Decline of Deviance*): blandness is measurable, and every claim must be checked against the source word for word.

## Measurable success criteria

| # | Criterion | Target | How it is measured |
|---|---|---|---|
| S1 | Happy path works end to end | 1 command fetches, filters, transforms and appends **20 postings** to the sheet | Demo run + `runs/{run_id}/summary.json` |
| S2 | No invalid row reaches the sheet | **0** rows that break the output contract | Tests feed broken LLM output and broken rows; the mock sheet stays unchanged |
| S3 | No invented facts, no hidden postings | **100 %** of quotes in the sheet appear word for word in the source posting; a posting with one bad fact is still written, without that fact | Checked by code on every record; tests feed a made-up quote and a "€2M funding" salary |
| S4 | No invented salary | **0** salaries in the sheet for postings that don't state one (**met: 0 of 10** in the first check; in a later dry run a funding amount passed as salary, which led to the "funding" rule; after it: 0 of 10) | Blind hand check: `python -m scripts.evaluate_labels` → [evidence/specificity_evaluation.md](../evidence/specificity_evaluation.md) |
| S5 | Fact extraction is useful | ~~≥ 80 % of the 8 facts × 20 postings match my hand labels~~ | **Not measured (cut on 2026-12-16 for time).** Future work; S4 and S6 cover the most important part |
| S6 | Labels are useful | The label matches my own judgement on **≥ 7 of 10** postings | **Not met.** First version (`read / skim / skip`, fact count): 1 of 10. Second version (`clear / some details / vague`, sentence tags, my labels asked one question only: "how much does this posting tell me?"): 4 of 10 on the development set, 6 of 10 on the blind set, at most one step off for 17 of 20; thresholds fitted on these 20 (Cohere). Same check with gpt-5.5 (2026-12-17): 3 of 10 and 3 of 10, 14 of 20 within one step, blind Spearman 0.71: the ranking holds, the thresholds don't transfer. See [evidence/specificity_evaluation.md](../evidence/specificity_evaluation.md) (gpt-5.5), [evidence/specificity_evaluation_cohere.md](../evidence/specificity_evaluation_cohere.md) and [evidence/ranking_experiments.md](../evidence/ranking_experiments.md) |
| S7 | Idempotent | A posting is **never written twice**: a second run over the same postings adds 0 rows (with the live API it may add *new* postings) | [evidence/day4_second_run_no_duplicates.txt](../evidence/day4_second_run_no_duplicates.txt), `test_second_run_adds_no_duplicate` |
| S8 | Failure handling | All **6 required failure cases** have a test and saved error evidence | `pytest` + `evidence/` folder |
| S9 | Reproducible | From a clean clone: the demo runs **without any key in ≤ 2 minutes**; live with one AI key; Sheets setup ≤ 15 minutes | Fresh venv from `requirements.txt` (pinned versions) |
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
- A web UI, a scheduler, notifications, or multiple users. (Exception added 2026-12-17: the static website in `web/`, a separate browser client that leaves `src/` unchanged.)
- The Week 2 embedding "AI default" score (a possible extension after the required path works).
