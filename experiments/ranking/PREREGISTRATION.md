# Blind test, fixed before labels and before any result (2026-12-16)

Method: code splits the posting into sentences; the LLM (gpt-5.5) tags each S / G / A (prompt in sentences.py);
2 runs per posting. Test set: 10 fresh postings in tab labels_blind (blind_10_source.json).

Scores, fixed now:
- ranking score = S / (S + G + 5)
- label rule: high if S/(S+G) >= 0.60 and S >= 12; medium if S/(S+G) >= 0.40 or S >= 8; else low

Measures: Spearman of ranking score vs human specificity labels (high=2, medium=1, low=0), per run;
exact label agreement; how many postings get the same tags in both runs. Baseline: current fact-count score.
Development-set result to compare against: Spearman 0.69 / 0.74.
