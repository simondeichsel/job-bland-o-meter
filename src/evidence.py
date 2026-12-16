"""Evidence: one JSON file per posting and one summary per run, in runs/{run_id}/.

The sheet row's evidence_ref points to the posting's file, so every row can be traced back to:
the source record, the exact LLM input, the raw LLM answer(s), the warnings, the row and the destination response.
No secrets are written here: only public job data, model names and token counts.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from src.input_validation import TIMEZONE

RUNS_DIR = Path("runs")


def new_run_id() -> str:
    return datetime.now(TIMEZONE).strftime("%Y-%m-%dT%H-%M-%S")


class RunEvidence:
    def __init__(self, run_id: str, root: Path = RUNS_DIR):
        self.run_id = run_id
        self.dir = root / run_id
        self.dir.mkdir(parents=True, exist_ok=True)

    def ref(self, job_id: str) -> str:
        """The value of the evidence_ref column."""
        return f"runs/{self.run_id}/{job_id}.json"

    def write_job(self, job_id: str, record: dict) -> Path:
        path = self.dir / f"{job_id}.json"
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
        return path

    def write_summary(self, summary: dict) -> Path:
        path = self.dir / "summary.json"
        path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
        return path
