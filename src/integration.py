"""Job Bland-o-Meter: the whole integration in one command.

    source (Arbeitnow API or a JSON file) → input validation → filter → LLM → answer checks → score → destination

Examples:
    python -m src.integration --demo                        # no key needed: recorded LLM answers, CSV output
    python -m src.integration                               # live: Arbeitnow → your LLM key → DESTINATION in .env
    python -m src.integration --destination sheets          # write to Google Sheets
    python -m src.integration --from-file examples/input_invalid.json   # see input errors
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from src.errors import IntegrationError
from src.evidence import RunEvidence, new_run_id
from src.input_validation import TIMEZONE, validate_batch
from src.llm_transform import Provider, build_messages, make_provider, record_reply, transform
from src.locations import germany_or_remote
from src.output_validation import validate_row
from src.records import SheetRow, ValidatedJob
from src.scoring import count_facts, count_tags, label_for, score_for
from src.sentences import split_units
from src.sheets_client import MockSheetClient, SheetClient, make_client
from src.source_client import DEFAULT_KEYWORDS, DEFAULT_PAGES, MAX_JOBS, MAX_PAGES, exclude_student_roles, fetch_jobs, filter_by_keywords, load_from_file

DEMO_FILE = Path("examples/demo_postings.json")
DEMO_SHEET = Path("output/demo_sheet.csv")
LOCATION_RULES = {"germany_or_remote": germany_or_remote, "any": None}
MAX_TELLING_CHARS = 250  # per telling sentence in the sheet cell; the full text is in the evidence file


@dataclass
class RunResult:
    run_id: str
    rows: list[SheetRow] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    fatal: str | None = None


def build_row(job: ValidatedJob, answer: dict, model: str, evidence_ref: str, run_date: str) -> SheetRow:
    """Deterministic: every column is copied from the source or computed by code from verified facts."""
    facts = answer["facts"]
    specific, generic = count_tags(answer["sentence_tags"])
    score = score_for(specific, generic)
    units = split_units(job["description_text"])
    telling = [_cut(units[n - 1]) for n in answer["telling_sentences"]]
    return {
        "job_id": job["job_id"],
        "run_date": run_date,
        "posted_date": job["posted_date"],
        "company": job["company"],
        "title": job["title"],
        "location": job["location"],
        "url": job["url"],
        "label": label_for(score),
        "specificity_score": score,
        "specific_sentences": specific,
        "generic_sentences": generic,
        "facts_found": count_facts(facts),
        "salary": facts["salary"] or "",
        "remote_policy": facts["remote_policy"]["value"],
        "telling_sentences": " | ".join(telling),
        "summary": answer["summary"],
        "model": model,
        "evidence_ref": evidence_ref,
    }


def _cut(sentence: str) -> str:
    sentence = sentence.replace(" | ", " / ")  # " | " separates the sentences in the cell
    return sentence if len(sentence) <= MAX_TELLING_CHARS else sentence[: MAX_TELLING_CHARS - 1].rstrip() + "…"


def select_jobs(valid: list[ValidatedJob], keywords: list[str], max_jobs: int, location_rule) -> list[ValidatedJob]:
    return filter_by_keywords(exclude_student_roles(valid), keywords, max_jobs=max_jobs, location_rule=location_rule)


def run(
    raw_records: list,
    provider: Provider,
    destination: SheetClient,
    *,
    keywords: list[str] = DEFAULT_KEYWORDS,
    max_jobs: int = 20,
    location_rule=germany_or_remote,
    dry_run: bool = False,
    record_replay: bool = False,
    evidence: RunEvidence | None = None,
    log=print,
) -> RunResult:
    """The pipeline for already-loaded source records. Returns what happened; never raises for one bad posting."""
    evidence = evidence or RunEvidence(new_run_id())
    result = RunResult(evidence.run_id)
    run_date = datetime.now(TIMEZONE).date().isoformat()

    try:
        destination.check_headers()
        known = destination.existing_job_ids()
    except IntegrationError as err:
        result.fatal = str(err)
        result.errors.append(err.to_dict())
        return _finish(result, evidence, provider, log)

    valid, rejected = validate_batch(raw_records, known_job_ids=known)
    result.counts.update(fetched=len(raw_records), valid=len(valid))
    for err in rejected:
        result.errors.append(err.to_dict())
        result.counts[err.code] += 1
        if err.code != "DUPLICATE_SOURCE_RECORD":
            log(f"  rejected  {err}")
    jobs = select_jobs(valid, keywords, max_jobs, location_rule)
    result.counts["selected"] = len(jobs)
    in_sheet = sum(1 for e in rejected if e.code == "DUPLICATE_SOURCE_RECORD" and "destination" in e.message)
    repeats = result.counts["DUPLICATE_SOURCE_RECORD"] - in_sheet
    log(f"{len(raw_records)} postings → {len(valid)} valid → {len(jobs)} selected · "
        f"{in_sheet} already in the destination, {repeats} repeated in the source · model: {provider.model}")

    for n, job in enumerate(jobs, 1):
        job_id = job["job_id"]
        record: dict = {"job_id": job_id, "source": job, "llm_input": build_messages(job)[1]["content"], "model": provider.model}
        try:
            outcome = transform(job, provider, on_reply=(lambda r, j=job_id: record_reply(j, r)) if record_replay else None)
            record.update(llm_attempts=outcome.attempts, usage=outcome.reply.usage, warnings=outcome.warnings, clean_answer=outcome.answer)
            row = validate_row(build_row(job, outcome.answer, outcome.reply.model, evidence.ref(job_id), run_date))
            record["row"] = row
            if dry_run:
                record["destination_response"] = "dry run: not written"
            else:
                record["destination_response"] = destination.append_row(row)
            result.rows.append(row)
            result.counts["written" if not dry_run else "dry_run"] += 1
            result.counts["warnings"] += len(outcome.warnings)
            note = f"  {len(outcome.warnings)} fact(s) removed" if outcome.warnings else ""
            log(f"  {n:>2}/{len(jobs)} {row['label']:<12} {row['specificity_score']:>3}  {job['company'][:22]:<22} {job['title'][:48]}{note}")
        except IntegrationError as err:
            record["error"] = err.to_dict()
            record["llm_attempts"] = getattr(err, "attempts", record.get("llm_attempts"))
            result.errors.append(err.to_dict())
            result.counts[err.code] += 1
            log(f"  {n:>2}/{len(jobs)} NOT WRITTEN  {err}")
            if err.code == "DEST_AUTH_ERROR":
                result.fatal = str(err)
                evidence.write_job(job_id, record)
                break
        evidence.write_job(job_id, record)

    return _finish(result, evidence, provider, log)


def _finish(result: RunResult, evidence: RunEvidence, provider: Provider, log) -> RunResult:
    summary = {
        "run_id": result.run_id,
        "model": provider.model,
        "provider": provider.name,
        "counts": dict(result.counts),
        "labels": dict(Counter(r["label"] for r in result.rows)),
        "rejected_at_input": [e for e in result.errors if e["code"].startswith("INPUT_")],
        "not_written": [e for e in result.errors if not e["code"].startswith("INPUT_") and e["code"] != "DUPLICATE_SOURCE_RECORD"],
        "fatal": result.fatal,
    }
    path = evidence.write_summary(summary)
    labels = ", ".join(f"{k} {v}" for k, v in sorted(summary["labels"].items())) or "none"
    log(f"\n{'FAILED: ' + result.fatal if result.fatal else 'Done'} · written {result.counts['written']} · "
        f"labels: {labels} · not written: {len(summary['not_written'])} · facts removed: {result.counts['warnings']}")
    log(f"Evidence: {path}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rate how much each job posting tells you (clear / some details / vague) and write it to a sheet.")
    parser.add_argument("--demo", action="store_true", help="no key needed: example postings + recorded LLM answers → output/demo_sheet.csv")
    parser.add_argument("--from-file", type=Path, help="read postings from a JSON file instead of the Arbeitnow API")
    parser.add_argument("--pages", type=int, default=DEFAULT_PAGES, choices=range(1, MAX_PAGES + 1), metavar=f"1-{MAX_PAGES}")
    parser.add_argument("--max-jobs", type=int, default=20, choices=range(1, MAX_JOBS + 1), metavar=f"1-{MAX_JOBS}")
    parser.add_argument("--location-rule", choices=list(LOCATION_RULES), default="germany_or_remote")
    parser.add_argument("--destination", choices=["mock", "sheets"], help="default: DESTINATION in .env, else mock")
    parser.add_argument("--provider", choices=["auto", "openai", "openrouter", "cohere", "replay"], help="default: LLM_PROVIDER in .env, else auto")
    parser.add_argument("--dry-run", action="store_true", help="do everything except writing to the destination")
    parser.add_argument("--exclude", type=Path, help="JSON file of postings to skip (e.g. the blind labelling set)")
    parser.add_argument("--record-replay", action="store_true", help=argparse.SUPPRESS)  # maintainer: refresh demo answers
    args = parser.parse_args(argv)
    load_dotenv(Path.cwd() / ".env")

    try:
        if args.demo:
            DEMO_SHEET.unlink(missing_ok=True)  # the demo starts fresh every time
            provider, destination = make_provider("replay"), MockSheetClient(DEMO_SHEET)
            raw = load_from_file(DEMO_FILE)
            location_rule = None
            print("DEMO: example postings, recorded LLM answers, output to", DEMO_SHEET)
        else:
            provider = make_provider(args.provider)
            destination = make_client(args.destination)
            raw = load_from_file(args.from_file) if args.from_file else fetch_jobs(pages=args.pages)
            location_rule = LOCATION_RULES[args.location_rule]
            if args.exclude:
                skip = {r.get("slug") for r in load_from_file(args.exclude) if isinstance(r, dict)}
                before = len(raw)
                raw = [r for r in raw if not (isinstance(r, dict) and r.get("slug") in skip)]
                print(f"Skipped {before - len(raw)} postings listed in {args.exclude}")
    except IntegrationError as err:
        print(f"FAILED: {err}")
        return 1

    result = run(
        raw, provider, destination, max_jobs=args.max_jobs, location_rule=location_rule,
        dry_run=args.dry_run, record_replay=args.record_replay,
    )
    if isinstance(destination, MockSheetClient) and result.rows and not args.dry_run:
        print(f"Rows: {destination.path}")
    return 1 if result.fatal else 0


if __name__ == "__main__":
    sys.exit(main())
