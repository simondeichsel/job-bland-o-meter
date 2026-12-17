"""Export what the website needs from the Python pipeline, so both use the same prompt and rules.

Run from the project folder:  python -m web.tools.export_from_python

Writes (all committed, the site is static):
- web/data/prompt.json     the system prompt and the scoring constants, copied from src/
- web/data/demo.json     the 7 demo postings, scored by the real pipeline from the recorded Cohere answers
- web/tests/fixtures.json  reference results (text, sentences, cleaned answer, score) for the JavaScript tests

Reads src/ only; changes nothing there.
"""

from __future__ import annotations

import json
from pathlib import Path

from src import scoring
from src.input_validation import validate_record
from src.llm_transform import SYSTEM_PROMPT, ReplayProvider, build_messages
from src.llm_validation import check_answer
from src.sentences import MAX_DESCRIPTION_CHARS, MAX_UNITS, MIN_UNIT_CHARS, split_units

WEB = Path(__file__).resolve().parents[1]
DEMO = Path("examples/demo_postings.json")


def _records() -> list[dict]:
    raw = json.loads(DEMO.read_text(encoding="utf-8"))
    return raw if isinstance(raw, list) else raw["data"]


def main() -> int:
    prompt = {
        "system_prompt": SYSTEM_PROMPT,
        "max_description_chars": MAX_DESCRIPTION_CHARS,
        "max_units": MAX_UNITS,
        "min_unit_chars": MIN_UNIT_CHARS,
        "short_posting_prior": scoring.SHORT_POSTING_PRIOR,
        "clear_min_score": scoring.CLEAR_MIN_SCORE,
        "some_min_score": scoring.SOME_MIN_SCORE,
        "thresholds_model": "command-a-03-2025",
    }
    replay = ReplayProvider()
    sample, fixtures = [], []
    for raw in _records():
        job = validate_record(raw, now=raw["created_at"])
        units = split_units(job["description_text"])
        messages = build_messages(job)
        reply = replay.complete(messages, job["job_id"])
        answer, warnings = check_answer(reply.text, job["description_text"], job["job_id"])
        s, g = scoring.count_tags(answer["sentence_tags"])
        score = scoring.score_for(s, g)
        result = {
            "job_id": job["job_id"], "company": job["company"], "title": job["title"],
            "location": job.get("location") or "", "remote": bool(job.get("remote")), "url": job["url"],
            "created_at": job["created_at"], "units": units, "answer": answer, "warnings": len(warnings),
            "specific": s, "generic": g, "score": score, "label": scoring.label_for(score),
            "model": reply.model.replace("replay of ", ""),
        }
        sample.append(result)
        fixtures.append({"raw": raw, "description_text": job["description_text"], "user_message": messages[1]["content"],
                         "raw_answer": reply.text, "expected": result})
    sample.sort(key=lambda r: r["score"], reverse=True)

    (WEB / "data").mkdir(exist_ok=True)
    (WEB / "data" / "prompt.json").write_text(json.dumps(prompt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (WEB / "data" / "demo.json").write_text(json.dumps(sample, ensure_ascii=False) + "\n", encoding="utf-8")
    (WEB / "tests").mkdir(exist_ok=True)
    (WEB / "tests" / "fixtures.json").write_text(json.dumps(fixtures, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK prompt.json · demo.json ({len(sample)} postings) · fixtures.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
