"""Round 3: create the labelling tabs for the consistency + method comparison (2026-12-17).

Tabs (created in the Google Sheet, old label tabs are hidden so earlier answers can't be seen):
  r3_relabel    the same 20 postings, shuffled, labelled again (high / medium / low)
  r3_pairs      30 pairs of those postings: which one tells a job seeker more? (A / B / equal)
  r3_sentences  every sentence of 2 postings, marked specific / generic / admin

Also writes experiments/ranking/round3_items.json (order, pairs, sentences), so the analysis uses exactly these.
Run once from the project folder:  python -m experiments.ranking.round3_make_sheet
"""

from __future__ import annotations

import json
import random
import sys
from itertools import combinations
from pathlib import Path

from dotenv import load_dotenv

from src.input_validation import validate_batch
from src.sentences import split_units
from src.sheets_client import GoogleSheetClient

HERE = Path(__file__).parent
SOURCES = [Path("examples/labelled_10_source.json"), Path("examples/blind_10_source.json")]
ITEMS = HERE / "round3_items.json"
SEED = 20261217
N_PAIRS = 30
# Sentence task: one posting where my old label and the tool agreed, one strong disagreement (diagnosis only).
SENTENCE_JOBS = ["Nebius", "Alphapet Ventures GmbH"]
HIDE = ["labels", "labels_blind"]


def load_jobs() -> list[dict]:
    raw = [r for path in SOURCES for r in json.loads(path.read_text(encoding="utf-8"))]
    valid, rejected = validate_batch(raw)
    assert len(valid) == 20 and not rejected, (len(valid), rejected)
    return valid


def pick_pairs(ids: list[str], rng: random.Random) -> list[tuple[str, str]]:
    """30 random pairs; every posting appears 3 times (20 × 3 / 2 = 30), no pair twice."""
    all_pairs = list(combinations(ids, 2))
    while True:
        rng.shuffle(all_pairs)
        count = {i: 0 for i in ids}
        picked = []
        for a, b in all_pairs:
            if count[a] < 3 and count[b] < 3:
                picked.append((a, b) if rng.random() < 0.5 else (b, a))
                count[a] += 1
                count[b] += 1
        if len(picked) == N_PAIRS:
            return picked


def dropdown(ws, col: int, rows: int, values: list[str]) -> dict:
    return {
        "setDataValidation": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "endRowIndex": rows + 1, "startColumnIndex": col, "endColumnIndex": col + 1},
            "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in values]}, "showCustomUi": True, "strict": True},
        }
    }


def write_tab(name: str, rows: list[list], col: int, values: list[str]):
    ws = GoogleSheetClient.from_env(name, create_tab=True).ws
    if ws.row_values(1):
        sys.exit(f"tab '{name}' is not empty; delete it first")
    ws.append_rows(rows, value_input_option="RAW")
    ws.spreadsheet.batch_update({"requests": [dropdown(ws, col, len(rows) - 1, values)]})
    ws.freeze(rows=1)
    return ws


def main() -> int:
    load_dotenv(".env")
    if ITEMS.exists():
        sys.exit(f"{ITEMS} exists; delete it to draw again")
    jobs = load_jobs()
    by_id = {j["job_id"]: j for j in jobs}
    rng = random.Random(SEED)

    order = [j["job_id"] for j in jobs]
    rng.shuffle(order)
    pairs = pick_pairs(order, rng)
    sentence_jobs = [next(j for j in jobs if j["company"] == c) for c in SENTENCE_JOBS]
    sentences = {j["job_id"]: split_units(j["description_text"]) for j in sentence_jobs}

    def name(i):
        return f"{by_id[i]['company']}: {by_id[i]['title']}"

    write_tab(
        "r3_relabel",
        [["no", "company", "title", "url", "specificity", "notes"]]
        + [[n, by_id[i]["company"], by_id[i]["title"], by_id[i]["url"], "", ""] for n, i in enumerate(order, 1)],
        4, ["high", "medium", "low"],
    )
    write_tab(
        "r3_pairs",
        [["pair", "A", "B", "more_specific", "A url", "B url", "notes"]]
        + [[n, name(a), name(b), "", by_id[a]["url"], by_id[b]["url"], ""] for n, (a, b) in enumerate(pairs, 1)],
        3, ["A", "B", "equal"],
    )
    write_tab(
        "r3_sentences",
        [["company", "no", "sentence", "my_tag"]]
        + [[by_id[i]["company"], n, s, ""] for i, units in sentences.items() for n, s in enumerate(units, 1)],
        3, ["specific", "generic", "admin"],
    )

    ss = GoogleSheetClient.from_env("r3_relabel").ws.spreadsheet
    ss.batch_update({"requests": [
        {"updateSheetProperties": {"properties": {"sheetId": ss.worksheet(t).id, "hidden": True}, "fields": "hidden"}}
        for t in HIDE
    ]})

    ITEMS.write_text(json.dumps({"seed": SEED, "order": order, "pairs": pairs, "sentences": sentences}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK r3_relabel 20 · r3_pairs {len(pairs)} · r3_sentences {sum(map(len, sentences.values()))} sentences; hidden: {', '.join(HIDE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
