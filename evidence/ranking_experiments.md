# Ranking experiments: can an LLM judge specificity less subjectively? (2026-12-16)

Raw material: [experiments/ranking/](../experiments/ranking/) (scripts, labels, LLM outputs, the rules fixed before the blind test).
All results are on 10 postings per set; with n = 10, a Spearman below about 0.64 cannot be told apart from chance.

## Timeline

| Step | What we did | Result |
|---|---|---|
| 1. First label check | 10 postings, my blind read / skim / skip labels vs the tool's labels | 1 of 10 agree. The tool said "read" for all 10 (scores 50–88). |
| 2. Why | Fact count measures *presence* (is a tools list there?), not *specificity* ("0-to-1", "human oversight" pass as facts) | Present ≠ specific |
| 3. Corpus measure, no LLM | Share of 4-word phrases also used by ≥ 10 other companies (2,650 postings) | Dominated by Arbeitnow's own footer and equal-opportunity text; no link to labels. Parked. |
| 4. LLM rubric 0–2 | 5 dimensions with fixed anchors; every rating needs a verbatim quote, checked by code; code adds up | Spearman 0.59 vs my read/skim/skip labels. Stable (9 of 10 identical over 2 runs). |
| 5. Stricter rubric 0–3 | Stricter wording, plus a list of "non-guessable facts" | Ratings went **up**; the fact list was padded to the maximum (8) every time. Absolute LLM grading stays generous. |
| 6. Sentence tagging | Code splits the posting into sentences; LLM tags each specific / generic / admin; code computes the share | Spearman −0.18 vs read/skim/skip. Tags looked defensible, so the problem was the labels. |
| 7. Re-label: specificity only | Same 10 postings, one written question: "how many concrete facts, regardless of whether I want the job?" | My two label sets agree at only **0.29**: read/skim/skip measured *interest*, not *specificity*. |
| 8. Against the new labels | All methods compared again | Current tool 0.07, rubric 0.09–0.12, sentence share 0.45–0.69, with a correction for short postings **0.69–0.74** |
| 9. Rules fixed in advance | Score formula and label thresholds written down **before** new labels and results ([PREREGISTRATION.md](../experiments/ranking/PREREGISTRATION.md)) | No tuning after seeing results |
| 10. Blind test | 10 fresh postings, labelled before anyone saw a score | Sentence tagging 0.47 / 0.55, current tool 0.48: **no clear improvement**. "High" found 2 of 2 with no false highs; medium vs low fails. |
| 11. Product change | Specific = "cannot be guessed from company **and** title"; bullets become separate sentences (one tag no longer covers a whole list); labels renamed `clear / some details / vague`; score-only thresholds 35 / 25 | Two near-identical template ads went from 40 vs 10 to 57 vs 50 (consistent). |
| 12. Final check (Cohere, both sets) | `python -m scripts.evaluate_labels` | Development 4 of 10, Spearman −0.08; blind 6 of 10, Spearman 0.73; 17 of 20 within one step. **Thresholds were fitted on these 20**, so this is not yet a confirmation. A funding amount passed as salary → new "funding" rule (S4). |
| 13. Same check with gpt-5.5 (2026-12-17, via OpenRouter) | Same code, same prompt, same 20 postings, other model | Blind Spearman **0.71** (Cohere 0.73), development 0.05 (−0.08): the **ranking** holds. But gpt-5.5 tags more sentences S, so scores rise and labels shift up: same label only 3 of 10 on both sets (Cohere 4 and 6); 14 of 20 within one step; 0 invented salaries. The 35 / 25 thresholds were fitted on Cohere's scores. |

## Learnings

1. **Define what you measure before you measure it.** My first labels mixed "is it concrete?" with "do I want this job?". The tool can only answer the first. Fit is out of scope (CV matching).
2. **Ask the human for one written question, not a gut label.** Writing the question down made my own labels less subjective. It is the same anchoring trick as in the LLM rubric.
3. **LLMs grade generously on absolute scales.** Stricter wording raised the ratings. Lists are padded to their maximum length.
4. **Narrow LLM decisions plus code arithmetic beat holistic LLM scores.** Tagging one sentence at a time, with code counting and every reason visible, was the most transparent and repeatable method.
5. **Length matters, but as content, not characters.** A share alone rewards short postings (8 of 9 sentences specific); a count alone rewards long ones. "High" needs both: ≥ 60 % specific and ≥ 12 specific sentences.
6. **The development set flatters.** 0.69–0.74 on the 10 postings I designed on became 0.47–0.55 on fresh postings. Without the blind test I would have shipped a false improvement.
7. **Fix the rules before you see the test results.** Otherwise "testing" is tuning.
8. **The user's real criterion appeared in the notes, not in the labels.** Several blind notes said the same: "could be guessed from company and title". The LLM asked a different question: "is this unusual compared with *other companies'* postings?". The next experiment uses the user's question.
9. **Small samples need humility.** With 10 postings, only big differences mean anything. Report that instead of hiding it.
10. **A good evaluation result can be "no change".** Two days before the demo, the right decision was not to change the contracts.
11. **The ranking travels across models, the thresholds don't.** Switching Cohere → gpt-5.5 kept the rank agreement on the blind set (0.73 → 0.71) but moved every score up, so fixed label cut-offs misfire. Thresholds belong to one model: change the model, re-check the cut-offs (or rank instead of label).

## Decision: what the score promises (2026-12-16)

Specific is not the same as good: a very specific posting may describe a strange or bad job. Decided:

- **The score measures how much a posting lets you decide, not how good the job is.** Specific = cheap to judge (a fast yes *or* a fast no). Bland = expensive to judge (research the company, apply blind, or learn it in the interview).
- **"Good" stays with the user:** the filter does relevance (title, region); the reading does fit. CV matching stays out of scope.
- **Labels renamed** from read / skim / skip (which suggested *interest*) to **clear / some details / vague** (what is actually measured).
- **The check is the user's own test:** a sentence counts as specific only if it says something about the job that could **not be guessed from the company and the title**.
- **Show why:** the row carries the posting's most telling sentences, so the reader judges "good" themselves.

## Closing slide ideas for Friday

**Headline:** "The Bland-o-Meter doesn't tell you if a job is good. It tells you how much the posting will tell you."

1. **Clear ≠ good.** A clear posting gives a fast yes or a fast no; both save time. A vague posting costs time before you know anything.
2. **Vague is a signal, not a verdict.** It can mean template hiring, an unclear team, or a pipeline ad, or sometimes a good reason (one posting looked for internal founders who define the product themselves). "Check before you invest time."
3. **The hard part was defining what we measure, not the AI.** My own two label sets agreed at only 0.29: one measured interest, one measured specificity.
4. **How we kept it honest:** rules fixed before the blind test; a development result of 0.69–0.74 shrank to about 0.5 on fresh postings, so the claim stays small.
5. **Split of work:** the LLM makes narrow, checkable decisions (one sentence at a time, quotes verified); code does the arithmetic and the label.
6. **Next:** a web interface (job + region → sorted by clarity, with the telling sentences shown), and a bigger blind test set.

Possible visual: a 2 × 2 with *clear / vague* against *good fit / bad fit*. The tool only moves postings along the clear–vague axis; the user decides the other one.
