import json, os, sys
sys.path.insert(0, ".")
os.chdir(".")
from dotenv import load_dotenv; load_dotenv(".env")
from src.input_validation import validate_batch
from src.sheets_client import GoogleSheetClient
from src.source_client import DEFAULT_KEYWORDS, exclude_student_roles, fetch_jobs, filter_by_keywords
OUT = "experiments/ranking/blind_10_source.json"
old = json.load(open("examples/labelled_10_source.json")) + json.load(open("examples/demo_postings.json"))
seen_co = {r["company_name"] for r in old}
raw = fetch_jobs(pages=10); valid, _ = validate_batch(raw)
cands = []
for k in range(0, len(valid), 40):
    cands += exclude_student_roles(filter_by_keywords(valid[k:k+40], DEFAULT_KEYWORDS, max_jobs=40, location_rule=None))
print(len(valid), 'valid,', len(cands), 'product jobs')
picked, cos = [], set(seen_co)
for r in cands:
    if r["company"] in cos: continue
    cos.add(r["company"]); picked.append(r)
    if len(picked) == 10: break
by = {r["slug"]: r for r in raw if isinstance(r, dict) and r.get("slug")}
json.dump([by[r["job_id"]] for r in picked], open(OUT, "w"), indent=2, ensure_ascii=False)
ws = GoogleSheetClient.from_env("labels_blind", create_tab=True).ws
ws.clear()
ws.append_rows([["job_id", "company", "title", "location", "url", "specificity", "notes"]] +
               [[r["job_id"], r["company"], r["title"], r["location"], r["url"], "", ""] for r in picked], value_input_option="RAW")
note = ("One question only: how many CONCRETE facts does this posting give about this job and this company, "
        "regardless of whether I want the job?\nCounts: named product/users/market/problem, numbers, team and reporting line, "
        "named clients, funding, named tools, concrete conditions (salary, contract, remote rules), hiring steps.\n"
        "Does not count: self-praise, standard duties, traits, years of experience, vague benefits.\n"
        "high = many concrete facts; medium = some; low = almost none.")
ws.spreadsheet.batch_update({"requests": [
    {"setDataValidation": {"range": {"sheetId": ws.id, "startRowIndex": 1, "endRowIndex": 11, "startColumnIndex": 5, "endColumnIndex": 6},
        "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": v} for v in ("high", "medium", "low")]}, "showCustomUi": True, "strict": True}}},
    {"updateCells": {"range": {"sheetId": ws.id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 5, "endColumnIndex": 6},
        "rows": [{"values": [{"note": note}]}], "fields": "note"}}]})
print(len(picked), "postings written")
for r in picked: print(f"  {r['company'][:24]:24} | {r['title'][:60]}")
