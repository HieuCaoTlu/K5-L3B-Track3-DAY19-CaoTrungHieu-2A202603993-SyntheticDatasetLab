"""Re-score every raw attempt with the current verifier and build the dataset.

  python build_dataset.py data/runs.jsonl --outdir data/dataset

Verdicts are recomputed from the raw model response (not copied from the log),
so anyone can re-derive every number from the raw JSONL + this repo.

Outputs
  kept.jsonl      PASS attempts, deduplicated per task on normalised SQL (SFT format: messages)
  rejected.jsonl  every FAIL attempt with reason + detail
  dpo_pairs.jsonl for tasks with both PASS and FAIL: (prompt, chosen=PASS, rejected=FAIL)
  stats.json      all counts printed below
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from sqlenv.env import SQLEnv
from sqlenv.verifier import verify


def _split(runs):
    """(model, 0 for basic seeds / 1000 for hard seeds) -> [attempts, passes]"""
    d = defaultdict(lambda: [0, 0])
    for r in runs:
        k = (r["model"], 1000 if r["seed"] >= 1000 else 0)
        d[k][0] += 1
        d[k][1] += r["v"]["verdict"] == "PASS"
    return d


def norm_sql(s):
    return re.sub(r"\s+", " ", (s or "").strip().rstrip(";")).lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--outdir", default="data/dataset")
    args = ap.parse_args()

    runs = [json.loads(l) for p in args.runs for l in Path(p).read_text(encoding="utf8").splitlines() if l.strip()]
    env, tasks = SQLEnv(), {}
    for r in runs:
        if r["seed"] not in tasks:
            env.reset(r["seed"])
            tasks[r["seed"]] = dict(env.task)
        t = tasks[r["seed"]]
        assert t["question"] == r["question"], f"task drift for seed {r['seed']}"
        if r["reason"] == "model_call_error":
            r["v"] = {"verdict": "FAIL", "reason": "model_call_error", "detail": r["detail"], "sql": None}
        else:
            r["v"] = verify(t, r["response"])

    by_task = defaultdict(list)
    for r in runs:
        by_task[r["task_id"]].append(r)

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    kept, rejected, pairs = [], [], []
    dup_pass = 0
    for tid, rs in sorted(by_task.items()):
        seen = set()
        for r in rs:
            if r["v"]["verdict"] == "PASS":
                key = norm_sql(r["v"]["sql"])
                if key in seen:
                    dup_pass += 1
                    continue
                seen.add(key)
                kept.append({"task_id": tid, "template": r["template"], "model": r["model"], "attempt": r["attempt"],
                             "messages": [{"role": "user", "content": r["prompt"]},
                                          {"role": "assistant", "content": r["response"]}],
                             "sql": r["v"]["sql"], "verifier": "PASS: visible DB + 2 hidden DBs"})
            else:
                rejected.append({"task_id": tid, "template": r["template"], "model": r["model"],
                                 "attempt": r["attempt"], "question": r["question"], "response": r["response"],
                                 "reason": r["v"]["reason"], "detail": r["v"]["detail"]})
        ok = [r for r in rs if r["v"]["verdict"] == "PASS"]
        bad = [r for r in rs if r["v"]["verdict"] == "FAIL" and r["v"]["reason"] != "model_call_error"]
        for a, b in zip(ok, bad):
            pairs.append({"task_id": tid, "prompt": a["prompt"], "chosen": a["response"],
                          "rejected": b["response"], "rejected_reason": b["v"]["reason"]})

    n = len(runs)
    n_pass = sum(r["v"]["verdict"] == "PASS" for r in runs)
    per_task = Counter()
    for tid, rs in by_task.items():
        p = sum(r["v"]["verdict"] == "PASS" for r in rs)
        per_task["all_pass" if p == len(rs) else "all_fail" if p == 0 else "mixed"] += 1
    tmpl = defaultdict(lambda: [0, 0])
    for r in runs:
        tmpl[r["template"]][0] += 1
        tmpl[r["template"]][1] += r["v"]["verdict"] == "PASS"
    stats = {
        "inputs": args.runs, "models": sorted({r["model"] for r in runs}),
        "attempts": n, "tasks": len(by_task), "pass": n_pass, "fail": n - n_pass,
        "pass_rate": round(n_pass / n, 3) if n else None,
        "kept_unique_pass": len(kept), "dropped_duplicate_pass": dup_pass,
        "rejected": len(rejected), "dpo_pairs": len(pairs),
        "tasks_by_outcome": dict(per_task),
        "fail_reasons": dict(Counter(r["v"]["reason"] for r in runs if r["v"]["verdict"] == "FAIL").most_common()),
        "pass_rate_by_template": {k: f"{p}/{a}" for k, (a, p) in sorted(tmpl.items())},
        "by_model": {m: {"attempts": len(rs_m), "pass": sum(r["v"]["verdict"] == "PASS" for r in rs_m),
                         "fail_reasons": dict(Counter(r["v"]["reason"] for r in rs_m
                                                      if r["v"]["verdict"] == "FAIL").most_common())}
                     for m in sorted({r["model"] for r in runs})
                     for rs_m in [[r for r in runs if r["model"] == m]]},
        "by_model_and_template_set": {f"{m} / {'hard' if s >= 1000 else 'basic'}": f"{p}/{a}"
                                      for (m, s), (a, p) in sorted(_split(runs).items())},
        "verdict_changed_vs_log":sum(r["v"]["verdict"] != r["verdict"] for r in runs),
    }
    for name, rows in [("kept", kept), ("rejected", rejected), ("dpo_pairs", pairs)]:
        with (out / f"{name}.jsonl").open("w", encoding="utf8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
