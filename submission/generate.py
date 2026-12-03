"""Run a model in SQLEnv many times and log every attempt with its verdict.

  python generate.py --model llama3.2:3b --seeds 0-11 --k 3 --out data/pilot.jsonl
  python generate.py --backend gemini --model gemini-2.5-flash-lite ...   (needs GEMINI_API_KEY)

Every attempt is appended to the --out JSONL (raw log, nothing dropped). Re-running
skips (task_id, attempt, model) already present, so an interrupted run can resume.
Filtering into the dataset is a separate step: build_dataset.py.
"""
import argparse
import json
import os
import time
from pathlib import Path

import requests

from sqlenv.env import SQLEnv

# GEMINI_API_KEY may live in submission/.env (git-ignored); never hard-code keys
_envfile = Path(__file__).parent / ".env"
if _envfile.exists():
    for _line in _envfile.read_text(encoding="utf8").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"'))


def call_ollama(model, prompt, temperature, seed):
    r = requests.post("http://localhost:11434/api/chat", timeout=600, json={
        "model": model, "stream": False, "think": False,
        "options": {"temperature": temperature, "seed": seed, "num_predict": 600},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


_gemini = None
def call_gemini(model, prompt, temperature, seed):
    global _gemini
    from google import genai
    from google.genai import types
    if _gemini is None:
        _gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    for wait in [10, 20, 40, 60, 60, 0]:      # free tier: back off on 429 / 503
        try:
            resp = _gemini.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature, seed=seed, max_output_tokens=800,
                    # least thinking each family allows (Gemini 3.x rejects thinking_budget=0)
                    thinking_config=(types.ThinkingConfig(thinking_budget=0) if model.startswith("gemini-2")
                                     else types.ThinkingConfig(thinking_level="minimal"))))
            return resp.text or ""
        except Exception as e:
            if wait and any(s in str(e) for s in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                print(f"  rate limited / unavailable, retry in {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise


def parse_seeds(s):
    a, _, b = s.partition("-")
    return range(int(a), int(b or a) + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["ollama", "gemini"], default="ollama")
    ap.add_argument("--model", default="llama3.2:3b")
    ap.add_argument("--seeds", default="0-11", help="task seeds, e.g. 0-59")
    ap.add_argument("--k", type=int, default=3, help="attempts per task")
    ap.add_argument("--temperature", type=float, default=0.8)
    ap.add_argument("--out", default="data/runs.jsonl")
    args = ap.parse_args()

    call = call_ollama if args.backend == "ollama" else call_gemini
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf8").splitlines():
            r = json.loads(line)
            done.add((r["task_id"], r["attempt"], r["model"]))

    env = SQLEnv()
    n_new = n_pass = 0
    with out.open("a", encoding="utf8") as f:
        for seed in parse_seeds(args.seeds):
            obs = env.reset(seed)
            for attempt in range(args.k):
                key = (obs["task_id"], attempt, args.model)
                if key in done:
                    continue
                t0 = time.time()
                try:
                    answer = call(args.model, obs["prompt"], args.temperature, seed * 100 + attempt)
                    err = None
                except Exception as e:          # logged, never silently dropped
                    answer, err = "", f"{type(e).__name__}: {e}"[:300]
                latency = round(time.time() - t0, 2)
                step = env.step(answer)["observation"]
                v = env.verify(answer)
                if err:
                    v.update(reason="model_call_error", detail=err)
                rec = {"task_id": obs["task_id"], "seed": seed, "template": env.task["template"],
                       "attempt": attempt, "backend": args.backend, "model": args.model,
                       "temperature": args.temperature, "question": env.task["question"],
                       "prompt": obs["prompt"], "response": answer, "sql": v["sql"],
                       "step_observation": step, "verdict": v["verdict"], "reason": v["reason"],
                       "detail": v["detail"], "checked_dbs": v["checked_dbs"],
                       "ref_sql": env.task["ref_sql"], "latency_s": latency}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                n_new += 1
                n_pass += v["verdict"] == "PASS"
                print(f"{obs['task_id']} #{attempt} {env.task['template']:20} {v['verdict']:4} {v['reason']:20} {latency}s",
                      flush=True)
    print(f"new attempts: {n_new}, PASS among them: {n_pass}")


if __name__ == "__main__":
    main()
