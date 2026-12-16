"""Experiment: objective 'generic wording' share per posting, measured against the week's corpus. No LLM.

For every 4-word phrase of a posting, count how many OTHER companies use the same phrase in the corpus.
generic_share = share of the posting's phrases used by >= MIN_COMPANIES other companies.
Usage: python generic_share.py CORPUS_RAW_JSON LABELLED_RAW_JSON
"""

import json
import re
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from src.input_validation import validate_batch  # noqa: E402

N = 4
MIN_COMPANIES = 10


def shingles(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + N]) for i in range(len(words) - N + 1)}


def build_index(jobs):
    companies_by_shingle = defaultdict(set)
    for j in jobs:
        for s in shingles(j["description_text"]):
            companies_by_shingle[s].add(j["company"].lower())
    return companies_by_shingle


def generic_share(job, index) -> tuple[float, list[str]]:
    own = job["company"].lower()
    sh = shingles(job["description_text"])
    common = [s for s in sh if len(index[s] - {own}) >= MIN_COMPANIES]
    return (len(common) / len(sh) if sh else 0.0), [" ".join(s) for s in sorted(common, key=lambda s: -len(index[s]))[:8]]


if __name__ == "__main__":
    corpus_raw = json.load(open(sys.argv[1]))
    labelled_raw = json.load(open(sys.argv[2]))
    corpus, _ = validate_batch(corpus_raw + labelled_raw, now=2_000_000_000)
    index = build_index(corpus)
    print(f"corpus: {len(corpus)} postings, {len({j['company'].lower() for j in corpus})} companies, {len(index)} phrases")
    labelled, _ = validate_batch(labelled_raw, now=2_000_000_000)
    out = {}
    for j in labelled:
        share, examples = generic_share(j, index)
        out[j["job_id"]] = share
        print(f"{share:6.1%}  {j['company'][:24]:24} | {', '.join(examples[:4])}")
    json.dump(out, open(sys.argv[3], "w"))
