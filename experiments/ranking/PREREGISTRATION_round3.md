# Round 3: how consistent are human and machine, and which method agrees best? (fixed 2026-12-17, before any label or result)

## Questions

1. How consistent is my own judgement? (sets the ceiling for any tool)
2. How consistent is the LLM with itself?
3. Which of four methods agrees best with my judgement of pairs?

## Data (drawn by `round3_make_sheet.py`, seed 20261217, saved in `round3_items.json`)

- The same 20 postings as before (10 development + 10 blind).
- `r3_relabel`: the 20 postings in shuffled order, labelled again high / medium / low, old labels hidden.
- `r3_pairs`: 30 random pairs, each posting in exactly 3 pairs: "which one tells a job seeker more?" A / B / equal.
- `r3_sentences`: every sentence of 2 postings (Nebius: old label and tool agreed; Alphapet: strong disagreement),
  marked specific / generic / admin. **Diagnosis only**: picked on purpose, so it does not count toward any score.
- Question for all tasks, unchanged: *does it say something about this job that I could not have guessed from the company and the title?*

## Methods (all Cohere `command-a-03-2025`, temperature 0; prompts fixed before I see any new human label)

| | Method | Score per posting |
|---|---|---|
| A | Current product: sentence tags S / G / A, **3 runs** | S / (S + G + 5) |
| B | Holistic: one score 0–10 with fixed level descriptions, plus up to 3 quotes as reasons (quotes checked) | the 0–10 score |
| C | Pairwise: the LLM gets both postings and picks the one that tells a job seeker more. Each pair is asked **in both orders** | per pair: a pick if both orders agree, else a tie |
| D | Checklist: 8 job-seeker questions; each answered *specifically*, *generically* or *not at all*, with a quote | specific = 1, generic = 0.5, not at all = 0; summed |

## Measures

**Primary: pair agreement.** Over my 30 pairs, excluding the ones I mark *equal*: the share where the method puts the
same posting first. A method tie (same score, or C's two orders disagree) counts 0.5.

**Ceiling: my own pair consistency.** The same pair agreement, computed from my *relabel* labels (a tie counts 0.5).
Also: exact agreement and Spearman between my new and my old labels.

**LLM self-consistency (A):** share of sentences with the same tag in all 3 runs; Spearman between runs' scores.

**C's position bias:** share of pairs where the answer flips when the order is swapped.

**Secondary:** Spearman of each method's score vs my relabel labels (high 2, medium 1, low 0).

**Sentence diagnosis:** agreement of my sentence marks with A's run-1 tags (specific vs not), and a list of disagreements by type.

## Decision rules

- With about 25 counted pairs, one pair is 4 percentage points; differences under **12 points** (3 pairs) are treated as noise.
- A method **beats A** only if its pair agreement is at least 12 points higher.
- If no method beats A, the product stays as it is, and the result is reported as is.
- Whatever wins is then checked once with gpt-5.5 on the same 30 pairs. No prompt changes after seeing results in this round.
