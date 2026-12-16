"""Compare the human labels in the 'labels' tab with the tool's labels (success criteria S4 and S6).

Runs the real pipeline (dry run, nothing is written to 'jobs') on exactly the 10 labelled postings,
then writes evidence/labels_evaluation.md. Refuses to run until all 10 rows are labelled, so the check stays blind.

Run:  python -m scripts.evaluate_labels [--provider openai|cohere]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.evidence import RunEvidence, new_run_id
from src.integration import run
from src.llm_transform import make_provider
from src.sheets_client import GoogleSheetClient, MockSheetClient
from src.source_client import load_from_file

SOURCE = Path("examples/labelled_10_source.json")
REPORT = Path("evidence/labels_evaluation.md")
ORDER = {"skip": 0, "skim": 1, "read": 2}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["openai", "cohere"], default=None)
    args = parser.parse_args()
    load_dotenv(".env")
    try:
        rows = GoogleSheetClient.from_env("labels").ws.get_all_records()
    except IntegrationError as err:
        print(f"FAIL {err}")
        return 1
    human = {r["job_id"]: r for r in rows}
    missing = [r["job_id"] for r in rows if r.get("my_label") not in ORDER or r.get("salary_stated") not in ("yes", "no")]
    if missing:
        print(f"Not all postings are labelled yet ({len(missing)} missing). Fill in my_label and salary_stated first.")
        return 1

    provider = make_provider(args.provider)
    run_id = new_run_id() + "-labels"
    result = run(
        load_from_file(SOURCE), provider, MockSheetClient(Path("output/labels_check.csv")),
        location_rule=None, max_jobs=50, dry_run=True, evidence=RunEvidence(run_id), log=lambda *a: None,
    )
    tool = {r["job_id"]: r for r in result.rows}

    lines, agree, near, invented, missed = [], 0, 0, [], []
    for job_id, h in human.items():
        t = tool.get(job_id)
        if t is None:
            lines.append(f"| {h['company']} | {h['title'][:45]} | {h['my_label']} | not written | – | – |")
            continue
        same = h["my_label"] == t["label"]
        agree += same
        near += abs(ORDER[h["my_label"]] - ORDER[t["label"]]) <= 1
        if h["salary_stated"] == "no" and t["salary"]:
            invented.append(job_id)
        if h["salary_stated"] == "yes" and not t["salary"]:
            missed.append(job_id)
        lines.append(
            f"| {h['company'][:24]} | {h['title'][:45]} | {h['my_label']} | {t['label']} ({t['specificity_score']}) | "
            f"{'✅' if same else '❌'} | {h['salary_stated']} / {'yes' if t['salary'] else 'no'} |"
        )

    n = len(human)
    report = [
        "# Blind hand check: my labels vs. the tool",
        "",
        f"Run `{run_id}` · model `{provider.model}` · {n} postings labelled by hand before seeing the tool's result.",
        "",
        "| Criterion | Target | Result |",
        "|---|---|---|",
        f"| S6 labels match my judgement | ≥ 7 of 10 | **{agree} of {n}** ({'met' if agree >= 7 else 'not met'}); within one step: {near} of {n} |",
        f"| S4 no invented salary | 0 | **{len(invented)}** ({'met' if not invented else 'not met'}) |",
        f"| salary stated but not found | – | {len(missed)} |",
        "",
        "| Company | Title | Me | Tool (score) | Same? | Salary stated: me / tool |",
        "|---|---|---|---|---|---|",
        *lines,
        "",
        f"Confusion (me → tool): {dict(Counter((human[j]['my_label'], tool[j]['label']) for j in tool if j in human))}",
    ]
    REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[4:9]))
    print(f"\nReport: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
