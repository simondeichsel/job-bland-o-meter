"""Round 3 analysis, exactly as fixed in PREREGISTRATION_round3.md. Reads the r3_* tabs and the method outputs.

Run from the project folder:  python -m experiments.ranking.round3_analyze [--model command-a-03-2025]
Writes evidence/round3_results.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path
from statistics import StatisticsError, correlation, mean

from dotenv import load_dotenv

from src.sheets_client import GoogleSheetClient

HERE = Path(__file__).parent
ITEMS = json.loads((HERE / "round3_items.json").read_text(encoding="utf-8"))
REPORT = Path("evidence/round3_results.md")
LEVEL = {"high": 2, "medium": 1, "low": 0}


def ranks(values):
    ordered = sorted(values)
    return [(2 * ordered.index(v) + ordered.count(v) - 1) / 2 for v in values]


def spearman(x, y):
    try:
        return round(correlation(ranks(x), ranks(y)), 2)
    except StatisticsError:
        return float("nan")


def sheet_rows(tab):
    return GoogleSheetClient.from_env(tab).ws.get_all_records()


def human_pairs():
    """[(a, b, winner or None for equal)] in items order; missing answers raise."""
    rows = sheet_rows("r3_pairs")
    out = []
    for (a, b), row in zip(ITEMS["pairs"], rows):
        choice = str(row["more_specific"]).strip()
        if choice not in ("A", "B", "equal"):
            sys.exit(f"pair {row['pair']} has no answer")
        out.append((a, b, {"A": a, "B": b}.get(choice)))
    return out


def agreement_from_scores(pairs, score):
    """Primary measure: share of non-equal human pairs ordered the same; a method tie counts 0.5."""
    points = []
    for a, b, winner in pairs:
        if winner is None:
            continue
        loser = b if winner == a else a
        sw, sl = score[winner], score[loser]
        points.append(1.0 if sw > sl else 0.5 if sw == sl else 0.0)
    return mean(points), len(points)


def agreement_c(pairs, c):
    points, flips = [], 0
    for a, b, winner in pairs:
        p1, p2 = c[f"{a}|{b}"]["pick"], c[f"{b}|{a}"]["pick"]
        pick = p1 if p1 == p2 else "equal"
        flips += p1 != p2
        if winner is not None:
            points.append(1.0 if pick == winner else 0.5 if pick == "equal" else 0.0)
    return mean(points), len(points), flips


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="command-a-03-2025")
    args = parser.parse_args()
    load_dotenv(".env")
    load = lambda m: json.loads((HERE / f"round3_{m}_{args.model}.json").read_text(encoding="utf-8"))
    A, B, C, D = load("A"), load("B"), load("C"), load("D")
    ids = ITEMS["order"]

    relabel = {i: LEVEL[str(r["specificity"]).strip()] for i, r in zip(ids, sheet_rows("r3_relabel"))}
    old = {**json.loads((HERE / "spec_labels.json").read_text()), **json.loads((HERE / "blind_labels.json").read_text())}
    old = {i: LEVEL[v] for i, v in old.items()}
    pairs = human_pairs()
    n_equal = sum(w is None for *_, w in pairs)

    # ---- consistency
    exact = sum(relabel[i] == old[i] for i in ids)
    within = sum(abs(relabel[i] - old[i]) <= 1 for i in ids)
    rho_old_new = spearman([old[i] for i in ids], [relabel[i] for i in ids])
    ceiling, n = agreement_from_scores(pairs, relabel)
    ceiling_old, _ = agreement_from_scores(pairs, old)

    runs = {r: {i: A[f"{r}:{i}"] for i in ids} for r in "123"}
    same_tags = total_tags = 0
    for i in ids:
        tag_lists = [runs[r][i]["tags"] for r in "123"]
        for tags in zip(*tag_lists):
            total_tags += 1
            same_tags += len(set(tags)) == 1
    run_rhos = [spearman([runs[x][i]["score"] for i in ids], [runs[y][i]["score"] for i in ids]) for x, y in combinations("123", 2)]

    # ---- methods
    rows = []
    a_runs = [agreement_from_scores(pairs, {i: runs[r][i]["score"] for i in ids})[0] for r in "123"]
    a_mean_score = {i: mean(runs[r][i]["score"] for r in "123") for i in ids}
    rows.append(("A. Sentence tags (current product), mean of 3 runs", mean(a_runs),
                 spearman([a_mean_score[i] for i in ids], [relabel[i] for i in ids]),
                 f"runs: {', '.join(f'{x:.0%}' for x in a_runs)}"))
    b_score = {i: B[i]["score"] if B[i]["score"] is not None else -1 for i in ids}
    verified = sum(B[i]["quotes_verified"] for i in ids), sum(len(B[i]["reasons"]) for i in ids)
    rows.append(("B. Holistic score 0-10", agreement_from_scores(pairs, b_score)[0],
                 spearman([b_score[i] for i in ids], [relabel[i] for i in ids]), f"quotes verified {verified[0]}/{verified[1]}"))
    c_agree, _, flips = agreement_c(pairs, C)
    rows.append(("C. Pairwise, both orders", c_agree, None, f"answer flips with order in {flips} of {len(pairs)} pairs"))
    d_score = {i: D[i]["score"] for i in ids}
    rows.append(("D. Checklist (8 questions)", agreement_from_scores(pairs, d_score)[0],
                 spearman([d_score[i] for i in ids], [relabel[i] for i in ids]), ""))

    best_other = max(rows[1:], key=lambda r: r[1])
    beats = best_other[1] - rows[0][1] >= 0.12

    # ---- sentence diagnosis (A run 1 vs my marks)
    mine = sheet_rows("r3_sentences")
    diag, agree_s, n_s, start = [], 0, 0, 0
    for jid, units in ITEMS["sentences"].items():  # the sheet lists the same sentences in the same order
        my = [str(r["my_tag"]).strip() for r in mine[start:start + len(units)]]
        start += len(units)
        tags = runs["1"][jid]["tags"]
        assert len(tags) == len(units), (jid, len(tags), len(units))
        for k, (u, m, t) in enumerate(zip(units, my, tags), 1):
            if not m:
                continue
            n_s += 1
            me_s, tool_s = m == "specific", t == "S"
            agree_s += me_s == tool_s
            if me_s != tool_s:
                diag.append((jid, k, m, t, u))

    L = [
        "# Round 3: consistency and method comparison (Cohere `" + args.model + "`)",
        "",
        "Rules fixed in advance: [PREREGISTRATION_round3.md](../experiments/ranking/PREREGISTRATION_round3.md).",
        f"Pairs: 30, of which {n_equal} marked *equal* by me, so **{n} pairs count**. One pair = {100 / n:.0f} points.",
        "",
        "## 1. How consistent am I?",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Same label as one day earlier (20 postings) | **{exact} of 20**; within one step {within} of 20 |",
        f"| Spearman old vs new labels | {rho_old_new} |",
        f"| **Ceiling:** my new labels vs my own pair answers | **{ceiling:.0%}** |",
        f"| My old labels vs my pair answers | {ceiling_old:.0%} |",
        "",
        "## 2. How consistent is the LLM? (method A, 3 runs)",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Sentences with the same tag in all 3 runs | {same_tags} of {total_tags} ({same_tags / total_tags:.0%}) |",
        f"| Spearman between runs' scores | {', '.join(map(str, run_rhos))} |",
        "",
        "## 3. Which method agrees best with my pairs?",
        "",
        "| Method | Pair agreement (primary) | Spearman vs my new labels | Note |",
        "|---|---|---|---|",
        f"| *Ceiling: my own labels* | *{ceiling:.0%}* | – | |",
        *[f"| {name} | **{agr:.0%}** | {'–' if rho is None else rho} | {note} |" for name, agr, rho, note in rows],
        "",
        f"**Decision rule (≥ 12 points better than A):** best other method is {best_other[0].split('.')[0]} at {best_other[1]:.0%} "
        f"vs A at {rows[0][1]:.0%} → {'**beats A**' if beats else '**does not beat A**'}.",
        "",
        "## 4. Sentence diagnosis (2 postings picked on purpose; not part of any score)",
        "",
        f"My marks vs A (run 1), specific or not: **{agree_s} of {n_s}** agree.",
        "",
        "| Posting | No. | Me | Tool | Sentence |",
        "|---|---|---|---|---|",
        *[f"| {jid[:28]} | {k} | {m} | {t} | {u[:110].replace('|', '/')} |" for jid, k, m, t, u in diag],
        "",
    ]
    REPORT.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:40]))
    print(f"\nReport: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
