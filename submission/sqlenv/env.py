"""SQLEnv: reset(seed) -> task, step(action) -> observation, verify -> PASS/FAIL.

State  : a shop DB built from the seed + one question.
Action : the model's answer text (must contain one ```sql block).
step   : runs the SQL read-only on the visible DB, returns rows or the error.
verify : see verifier.py (visible DB + 2 hidden random DBs + 2 hidden edge-case DBs).
"""
import os
import random

from .db import SCHEMA, build_db
from .tasks import BASIC, HARD, TEMPLATES
from .verifier import SQLRunError, extract_sql, normalize, run_sql, verify

BASIC_IDS = [f.__name__[2:] for f in BASIC]
HARD_IDS = [f.__name__[2:] for f in HARD]


def template_for(seed: int) -> str:
    """Seeds 0-999 -> basic templates (seed % 12); seeds >= 1000 -> hard templates ((seed-1000) % 7)."""
    return BASIC_IDS[seed % len(BASIC_IDS)] if seed < 1000 else HARD_IDS[(seed - 1000) % len(HARD_IDS)]
N_VARIANTS = 2
# LAB19_DEFINED_EDGE=0 reproduces the verifier before the NULL-answer fix (see _edge_seeds)
USE_DEFINED_EDGE = os.environ.get("LAB19_DEFINED_EDGE", "1") != "0"

PROMPT = """Ban la tro ly viet SQL cho SQLite. Co so du lieu co schema sau:

{schema}
Cau hoi: {question}

Viet MOT cau lenh SELECT (SQLite) tra loi cau hoi. Dat cau SQL trong mot khoi ```sql ... ```."""


class SQLEnv:
    def __init__(self):
        self.task = None
        self.trajectory = []

    def reset(self, seed: int) -> dict:
        """Same seed -> same task. Templates are balanced within each seed range."""
        rng = random.Random(seed)
        tid = template_for(seed)
        for attempt in range(50):          # resample params until the task is sound
            question, ref_sql, ordered = TEMPLATES[tid](rng)
            db_seed = seed * 1000 + attempt
            main = run_sql(build_db(db_seed), ref_sql)
            if not main[1] or main[1] == [(None,)]:
                continue                   # empty / NULL answer: not a useful task
            variant_seeds, results = [], [normalize(main[1], ordered)]
            for v in range(1, 40):         # hidden DBs whose answer differs from main
                vs = db_seed * 100 + v
                r = normalize(run_sql(build_db(vs), ref_sql)[1], ordered)
                if r and r != [(("null",),)] and r != results[0]:
                    variant_seeds.append(vs)
                    results.append(r)
                if len(variant_seeds) == N_VARIANTS:
                    break
            if len(variant_seeds) == N_VARIANTS:
                break
        else:
            raise RuntimeError(f"could not build a sound task for seed {seed}")
        self.task = {"task_id": f"t{seed:04d}", "seed": seed, "template": tid, "question": question,
                     "ref_sql": " ".join(ref_sql.split()), "ordered": ordered,
                     "db_seed": db_seed, "variant_seeds": variant_seeds,
                     "edge_seeds": self._edge_seeds(db_seed, ref_sql)}
        self.trajectory = []
        return {"prompt": self.prompt(), "task_id": self.task["task_id"]}

    @staticmethod
    def _edge_seeds(db_seed, ref_sql):
        """2 edge-case hidden DBs on which the reference answer is DEFINED.
        Patch after reading rejected samples: on some edge DBs no customer had two
        cancelled orders, the reference max-gap was NULL and a model answering 0
        (COALESCE) was failed although the question never says what to return then.
        A DB where the question has no defined answer is not a fair test."""
        if not USE_DEFINED_EDGE:
            return [db_seed * 100 + 90, db_seed * 100 + 91]
        seeds = []
        for v in range(90, 190):
            rows = run_sql(build_db(db_seed * 100 + v, edge=True), ref_sql)[1]
            if rows != [(None,)]:
                seeds.append(db_seed * 100 + v)
            if len(seeds) == 2:
                return seeds
        raise RuntimeError("no edge DB with a defined answer")

    def prompt(self) -> str:
        return PROMPT.format(schema=SCHEMA, question=self.task["question"])

    def step(self, action: str) -> dict:
        """Execute the model's SQL on the visible DB and return what it would see."""
        sql = extract_sql(action)
        if sql is None:
            obs = {"ok": False, "error": "no_sql_block"}
        else:
            try:
                n_cols, rows = run_sql(build_db(self.task["db_seed"]), sql)
                obs = {"ok": True, "n_cols": n_cols, "rows": [list(r) for r in rows[:10]], "n_rows": len(rows)}
            except SQLRunError as e:
                obs = {"ok": False, "error": e.code, "detail": e.detail[:200]}
        self.trajectory.append({"action": action, "observation": obs})
        return {"observation": obs, "done": True}   # single-turn environment

    def verify(self, action: str) -> dict:
        return verify(self.task, action)
