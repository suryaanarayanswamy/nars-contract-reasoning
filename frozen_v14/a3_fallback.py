"""Safety net: use the pipeline's label only when its translation raised no real flag; otherwise report the plain-LLM label.
Offline (no API, no ONA): it only reads two saved result files.
  python3 a3_fallback.py fresh15_baseline_results.json fresh15_a3_results.json
Both numbers are printed so the raw pipeline and the safe version stay separate in a report."""
import json, sys
from collections import Counter

LABELS = ("Entailment", "Contradiction", "NotMentioned")


def real_flags(r):
    return [f for f in (r.get("flags") or []) if f.get("level") != "info"]


def main(base_path, pipe_path):
    base = {r["id"]: r for r in json.load(open(base_path))}
    pipe = {r["id"]: r for r in json.load(open(pipe_path))}
    ids = [i for i in pipe if i in base]
    rows, used = [], 0
    for i in ids:
        p, b = pipe[i], base[i]
        fl = real_flags(p)
        safe = b["predicted_label"] if fl else p["predicted_label"]
        used += bool(fl)
        rows.append((i, p["correct_label"], b["predicted_label"], p["predicted_label"], safe, [f["type"] for f in fl][:3]))
    n = len(rows)
    def acc(k): return sum(1 for r in rows if r[k] == r[1])
    print(f"rows: {n}   (pipeline flagged on {used} rows -> plain label used there)\n")
    print(f"  plain LLM                 {acc(2):>3d}/{n}  {acc(2)/n:4.0%}")
    print(f"  pipeline (raw)            {acc(3):>3d}/{n}  {acc(3)/n:4.0%}")
    print(f"  pipeline + flag fallback  {acc(4):>3d}/{n}  {acc(4)/n:4.0%}\n")
    unflag = [r for r in rows if not r[5]]
    if unflag:
        print(f"  on the {len(unflag)} UNFLAGGED rows the pipeline is right {sum(r[3]==r[1] for r in unflag)}/{len(unflag)}; plain LLM {sum(r[2]==r[1] for r in unflag)}/{len(unflag)}")
    flg = [r for r in rows if r[5]]
    if flg:
        print(f"  on the {len(flg)} FLAGGED rows the pipeline is right {sum(r[3]==r[1] for r in flg)}/{len(flg)}; plain LLM {sum(r[2]==r[1] for r in flg)}/{len(flg)}")
    print("\n  id        gold           plain          pipeline       safe           flags")
    for i, g, b, p, s, f in rows:
        print(f"  {i:9s} {g:14s} {b:14s} {p:14s} {s:14s} {', '.join(f)}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
