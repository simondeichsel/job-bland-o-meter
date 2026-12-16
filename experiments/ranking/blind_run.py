import json, sys
sys.path.insert(0, "experiments/ranking/exp")
from sentences import judge, OpenAIProvider, validate_batch
E = "experiments/ranking/"
jobs, _ = validate_batch(json.load(open(E + "blind_10_source.json")), now=2_000_000_000)
p = OpenAIProvider(); out = {}
for n, j in enumerate(jobs, 1):
    out[j["job_id"]] = [judge(p, j) for _ in range(2)]
    json.dump(out, open(E + "blind_out.json", "w"), indent=1, ensure_ascii=False)
    print(f"{n}/{len(jobs)} done")  # no scores printed: the human labels first
