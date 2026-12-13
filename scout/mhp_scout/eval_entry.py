"""Unattended eval entry point for Proving Ground.
python -m mhp_scout.eval_entry --in cases.jsonl --out results.jsonl [--model <ref>]
Input line:  {"case_id": "...", "question": "..."}
Output line: one result per case, same case_id (schema in ../shared/contracts/scout.md)."""
import argparse
import os
import json
import sys
import traceback

from . import mhp_llm
from .config import ROLE_MAIN, shelved_reason


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="out", required=True)
    ap.add_argument("--model", help="main model ref (endpoint:model); default = MHP_MODEL_DEFAULT")
    ap.add_argument("--minweb", action="store_true",
                    help="grade against the frozen mini web (shared/datasets/scout/minweb) instead of live search")
    a = ap.parse_args()
    if a.minweb:
        os.environ["SCOUT_SEARCH"] = "minweb"
    why = shelved_reason(a.model or ROLE_MAIN)
    if why:                      # not a crash: exit code 2 means "shelved, no keys"
        print(why, file=sys.stderr)
        sys.exit(2)
    from .pipeline import Research
    total = 0.0
    with open(a.inp, encoding="utf-8") as fin, open(a.out, "w", encoding="utf-8") as fout:
        for n, line in enumerate(fin, 1):
            line = line.strip()
            if not line:
                continue
            case = json.loads(line)
            cid = str(case.get("case_id", f"line{n}"))
            q = case.get("question", "")
            print(f"[{cid}] {q}", file=sys.stderr)
            try:
                res = Research(q, case_id=cid, log=lambda m: print(f"  {m}", file=sys.stderr), model=a.model).run()
            except Exception as e:      # one bad case never stops the run
                traceback.print_exc(file=sys.stderr)
                res = {"case_id": cid, "status": "error", "briefing_md": "", "claims": [], "conflicts": [],
                       "unverified": [], "confidence": 0.0, "cost_usd": 0.0, "latency_ms": 0,
                       "search_provider": None, "usage": {"model": mhp_llm.resolve(a.model or ROLE_MAIN)},
                       "stop_note": f"{type(e).__name__}: {e}"}
            total += res.get("cost_usd", 0.0)
            fout.write(json.dumps(res, ensure_ascii=False) + "\n")
            fout.flush()
    print(f"done. total cost ${total:.3f}", file=sys.stderr)


if __name__ == "__main__":
    main()
