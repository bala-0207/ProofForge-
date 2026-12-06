import argparse, json, re, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--results", required=True)
ap.add_argument("--f2p", required=True)
ap.add_argument("--p2p", required=True)
ap.add_argument("--reward-out", required=True)
ap.add_argument("--breakdown-out", required=True)
a = ap.parse_args()

res_path = Path(a.results)
if not res_path.exists():
    sys.exit(1)          # pytest never ran -> no reward written -> Harbor null = env crash

results = json.loads(res_path.read_text())
f2p = json.loads(Path(a.f2p).read_text())
p2p = json.loads(Path(a.p2p).read_text())

p2p_failed = [t for t in p2p if results.get(t) != "passed"]
f2p_passed = [t for t in f2p if results.get(t) == "passed"]

if p2p_failed:
    reward = 0.0
else:
    reward = len(f2p_passed) / len(f2p) if f2p else 0.0

per_req: dict[str, list[int]] = {}
for t in f2p:
    m = re.search(r"::test_(r\d+)_", t)
    key = m.group(1).upper() if m else "UNTAGGED"
    per_req.setdefault(key, [0, 0])
    per_req[key][1] += 1
    if t in f2p_passed:
        per_req[key][0] += 1

Path(a.reward_out).write_text(f"{reward}\n")
Path(a.breakdown_out).write_text(json.dumps({
    "reward": reward,
    "f2p_passed": len(f2p_passed), "f2p_total": len(f2p),
    "f2p_failed": [t for t in f2p if t not in f2p_passed][:50],
    "p2p_failed": p2p_failed[:50], "p2p_failed_count": len(p2p_failed),
    "per_requirement": per_req,
}, indent=2))
