"""Compare human specificity labels with the tool's labels (success criteria S4 and S6).

Two hand-labelled sets in the Google Sheet, both labelled before anyone saw the tool's result:
- tab 'labels'       (examples/labelled_10_source.json): the development set the method was designed on
- tab 'labels_blind' (examples/blind_10_source.json):    the blind test set

Each row has a 'specificity' label: high / medium / low ("how many concrete facts does this posting give about
this job, regardless of whether I want it?"). They map to the tool's labels clear / some details / vague.
Runs the real pipeline as a dry run (nothing is written to 'jobs') and writes evidence/specificity_evaluation.md.
The older read / skim / skip check is kept in evidence/labels_evaluation.md.

Run:  python -m scripts.evaluate_labels [--provider openai|openrouter|cohere]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from statistics import StatisticsError, correlation

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.evidence import RunEvidence, new_run_id
from src.integration import run
from src.llm_transform import make_provider
from src.sheets_client import GoogleSheetClient, MockSheetClient
from src.source_client import load_from_file

SETS = [("development", "labels", Path("examples/labelled_10_source.json")), ("blind test", "labels_blind", Path("examples/blind_10_source.json"))]
REPORT = Path("evidence/specificity_evaluation.md")
HUMAN_TO_TOOL = {"high": "clear", "medium": "some details", "low": "vague"}
ORDER = {"vague": 0, "some details": 1, "clear": 2}


def ranks(values: list[float]) -> list[float]:
    ordered = sorted(values)
    return [(2 * ordered.index(v) + ordered.count(v) - 1) / 2 for v in values]


def spearman(a: list[float], b: list[float]) -> str:
    try:
        return f"{correlation(ranks(a), ranks(b)):.2f}"
    except StatisticsError:
        return "n/a"


def evaluate(name: str, tab: str, source: Path, provider, run_id: str) -> tuple[list[str], list[str]]:
    rows = GoogleSheetClient.from_env(tab).ws.get_all_records()
    missing = [r["job_id"] for r in rows if r.get("specificity") not in HUMAN_TO_TOOL]
    if missing:
        raise SystemExit(f"Tab '{tab}': {len(missing)} postings have no specificity label yet. Label them first.")
    result = run(
        load_from_file(source), provider, MockSheetClient(Path(f"output/labels_check_{tab}.csv")),
        location_rule=None, max_jobs=50, dry_run=True, evidence=RunEvidence(f"{run_id}-{tab}"), log=lambda *a: None,
    )
    tool = {r["job_id"]: r for r in result.rows}
    lines, agree, near, scores, humans, invented = [], 0, 0, [], [], []
    for h in rows:
        want = HUMAN_TO_TOOL[h["specificity"]]
        t = tool.get(h["job_id"])
        if t is None:
            lines.append(f"| {h['company'][:24]} | {h['title'][:45]} | {want} | not written | – |")
            continue
        agree += t["label"] == want
        near += abs(ORDER[t["label"]] - ORDER[want]) <= 1
        scores.append(t["specificity_score"])
        humans.append(ORDER[want])
        if h.get("salary_stated") == "no" and t["salary"]:
            invented.append(h["job_id"])
        lines.append(
            f"| {h['company'][:24]} | {h['title'][:45]} | {want} | {t['label']} ({t['specificity_score']}; "
            f"{t['specific_sentences']} S / {t['generic_sentences']} G) | {'✅' if t['label'] == want else '❌'} |"
        )
    n = len(rows)
    summary = [
        f"| {name} (`{tab}`) | **{agree} of {n}** | {near} of {n} | {spearman(scores, humans)} | "
        f"{len(invented) if any('salary_stated' in r for r in rows) else '–'} |"
    ]
    table = [
        f"### {name} (`{tab}`)", "",
        "| Company | Title | Me | Tool (score; sentences) | Same? |", "|---|---|---|---|---|", *lines, "",
    ]
    return summary, table


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["openai", "openrouter", "cohere"], default=None)
    args = parser.parse_args()
    load_dotenv(".env")
    try:
        provider = make_provider(args.provider)
        run_id = new_run_id() + "-labels"
        parts = [evaluate(name, tab, source, provider, run_id) for name, tab, source in SETS]
    except IntegrationError as err:
        print(f"FAIL {err}")
        return 1
    report = [
        "# Specificity check: my labels vs. the tool",
        "",
        f"Run `{run_id}` · model `{provider.model}` · labels made before seeing the tool's result.",
        "Mapping: high → clear, medium → some details, low → vague. Spearman: rank agreement of the score with my labels (−1 to 1);",
        "with 10 postings per set, values below about 0.64 cannot be told apart from chance.",
        "",
        "| Set | Same label (S6 target ≥ 7 of 10) | Within one step | Spearman | Invented salaries (S4) |",
        "|---|---|---|---|---|",
        *[line for summary, _ in parts for line in summary],
        "",
        *[line for _, table in parts for line in table],
    ]
    REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[6:10]))
    print(f"\nReport: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
