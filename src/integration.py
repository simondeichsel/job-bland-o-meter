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
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from src import console as ui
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


def _short(text: str, width: int) -> str:
    """For the terminal only: cut at a word boundary and mark it with …"""
    if len(text) <= width:
        return text
    cut = text[: width - 1].rsplit(" ", 1)[0].rstrip(" -/,(")
    return (cut or text[: width - 1]) + "…"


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
        return _finish(result, evidence, provider, log, _rows_path(destination))

    valid, rejected = validate_batch(raw_records, known_job_ids=known)
    result.counts.update(fetched=len(raw_records), valid=len(valid))
    jobs = select_jobs(valid, keywords, max_jobs, location_rule)
    result.counts["selected"] = len(jobs)
    in_sheet = sum(1 for e in rejected if e.code == "DUPLICATE_SOURCE_RECORD" and "destination" in e.message)
    repeats = sum(1 for e in rejected if e.code == "DUPLICATE_SOURCE_RECORD") - in_sheet
    log(ui.title("Step 1 · Input check (code, before any AI call)"))
    where = "product roles in Germany or remote" if location_rule is germany_or_remote else "product roles"
    log(f"  {ui.bold(str(len(raw_records)))} postings → {ui.bold(str(len(valid)))} valid → "
        f"{ui.bold(str(len(jobs)))} selected for the AI" + ui.dim(f"  (filter: {where}, newest {max_jobs} at most)"))
    if in_sheet or repeats:
        log(ui.dim(f"  skipped: {in_sheet} already in the destination, {repeats} repeated in the source"))
    for err in rejected:
        result.errors.append(err.to_dict())
        result.counts[err.code] += 1
        if err.code != "DUPLICATE_SOURCE_RECORD":
            for line in ui.error_lines(err.code, err.message, err.job_id, err.field):
                log(line)

    log(ui.title("Step 2 · AI tags each sentence → code checks the answer → write"))
    if not jobs:
        log(ui.dim("  nothing to send to the AI: no posting passed the input check and filters"))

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
            removed = len(outcome.warnings)
            note = ui.dim(f"  {removed} fact{'s' if removed != 1 else ''} removed") if removed else ""
            counter, score = ui.dim(f"{n:>2}/{len(jobs)}"), ui.bold(f"{row['specificity_score']:>3}")
            log(f"  {counter} {ui.green(ui.OK)} {ui.label(row['label'])} {score}  {_short(job['company'], 16):<16} {_short(job['title'], 40):<40}{note}")
        except IntegrationError as err:
            record["error"] = err.to_dict()
            record["llm_attempts"] = getattr(err, "attempts", record.get("llm_attempts"))
            result.errors.append(err.to_dict())
            result.counts[err.code] += 1
            counter = ui.dim(f"{n:>2}/{len(jobs)}")
            log(f"  {counter} {ui.red(ui.FAIL)} {ui.red(ui.bold('not written'))}  {_short(job['company'], 16)} · {_short(job['title'], 40)}")
            for line in ui.error_lines(err.code, err.message, None, err.field, indent=8):
                log(line)
            if err.code == "DEST_AUTH_ERROR":
                result.fatal = str(err)
                evidence.write_job(job_id, record)
                break
        evidence.write_job(job_id, record)

    return _finish(result, evidence, provider, log, _rows_path(destination))


def _rows_path(destination: SheetClient) -> Path | None:
    return destination.path if isinstance(destination, MockSheetClient) else None


def _finish(result: RunResult, evidence: RunEvidence, provider: Provider, log, rows_path: Path | None = None) -> RunResult:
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
    written, dry = result.counts["written"], result.counts["dry_run"]
    rejected_input = len(summary["rejected_at_input"])
    not_written = len(summary["not_written"])

    log(ui.title("Result"))
    if result.fatal:
        fatal = next((e for e in reversed(result.errors) if str(e.get("code")) in result.fatal), None)
        log(ui.fail_line("FAILED: the run stopped"))
        if fatal:
            for line in ui.error_lines(fatal["code"], fatal["message"], fatal.get("job_id"), fatal.get("field"), indent=4):
                log(line)
        else:
            log(f"    {result.fatal}")
    elif written or dry:
        verb = f"{written} rows written" if written else f"{dry} rows ready (dry run: nothing written)"
        log(ui.ok_line(f"Done: {verb}"))
    elif rejected_input and not result.counts["valid"]:
        log(ui.note_line(f"0 rows written: all {rejected_input} postings failed the input check"))
        log(ui.dim("    the run itself worked: bad input was stopped before any AI call, nothing was written"))
    else:
        log(ui.note_line("0 rows written"))

    labels = summary["labels"]
    if labels:
        order = [k for k in ("clear", "some details", "vague") if k in labels]
        log(ui.field("Labels", " · ".join(f"{ui.LABEL_COLOURS[k](k)} {labels[k]}" for k in order)))
    if result.rows:
        log(ui.field("Facts removed", f"{result.counts['warnings']}  " + ui.dim("(quotes not found word for word in the ad; the rows are kept)")))
    if rejected_input:
        log(ui.field("Rejected", f"{rejected_input} at the input check"))
    if not_written:
        log(ui.field("Not written", f"{not_written}  " + ui.dim("(the next run retries them)")))
    if rows_path and result.rows and written:
        log(ui.field("Rows", str(rows_path)))
    log(ui.field("Evidence", str(path)))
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
    print(ui.title("Job Bland-o-Meter · how much does each job ad tell you?"))

    try:
        if args.demo:
            DEMO_SHEET.unlink(missing_ok=True)  # the demo starts fresh every time
            provider, destination = make_provider("replay"), MockSheetClient(DEMO_SHEET)
            print(ui.field("Mode", ui.bold("demo") + ui.dim("  (7 real ads, recorded AI answers, no key needed)")))
            print(ui.field("Source", str(DEMO_FILE)))
            raw = load_from_file(DEMO_FILE)
            location_rule = None
        else:
            provider = make_provider(args.provider)
            destination = make_client(args.destination)
            print(ui.field("Mode", ui.bold("dry run") + ui.dim("  (nothing is written)") if args.dry_run else ui.bold("live")))
            if args.from_file:
                print(ui.field("Source", f"file {args.from_file}"))
                raw = load_from_file(args.from_file)
            else:
                print(ui.field("Source", f"Arbeitnow job API, {args.pages} page{'s' if args.pages != 1 else ''} of up to 300 ads") + ui.dim("  fetching…"))
                raw = fetch_jobs(pages=args.pages)
            location_rule = LOCATION_RULES[args.location_rule]
            if args.exclude:
                skip = {r.get("slug") for r in load_from_file(args.exclude) if isinstance(r, dict)}
                before = len(raw)
                raw = [r for r in raw if not (isinstance(r, dict) and r.get("slug") in skip)]
                print(ui.field("Excluded", f"Skipped {before - len(raw)} postings listed in {args.exclude}"))
        print(ui.field("AI", _describe_ai(provider)))
        print(ui.field("Destination", _describe(destination)))
    except IntegrationError as err:
        print(ui.title("Result"))
        print(ui.fail_line("FAILED: the run could not start"))
        for line in ui.error_lines(err.code, err.message, err.job_id, err.field, indent=4):
            print(line)
        return 1
    except ModuleNotFoundError as err:  # setup problem, not a contract error: no error code, just the fix
        print(ui.title("Result"))
        print(ui.fail_line("FAILED: the run could not start"))
        print(f"    Python package '{err.name}' is not installed in this Python ({sys.executable})")
        print("    Fix: activate the project's environment:  source .venv/bin/activate")
        print("    or install the dependencies here:         python -m pip install -r requirements.txt")
        return 1

    result = run(
        raw, provider, destination, max_jobs=args.max_jobs, location_rule=location_rule,
        dry_run=args.dry_run, record_replay=args.record_replay,
    )
    return 1 if result.fatal else 0


def _describe_ai(provider: Provider) -> str:
    if provider.name != "replay":
        return f"{provider.name} · {provider.model}"
    directory = getattr(provider, "directory", None)
    models = sorted({json.loads(f.read_text(encoding="utf-8")).get("model", "?") for f in directory.glob("*.json")}) if directory else []
    return "recorded answers from " + (", ".join(models) or "an earlier run")


def _describe(destination: SheetClient) -> str:
    if isinstance(destination, MockSheetClient):
        return f"mock sheet (CSV file) {destination.path}"
    return "Google Sheets, tab 'jobs'"

if __name__ == "__main__":
    sys.exit(main())
