"""Red team the verifier: play a lazy / cheating model before the real model runs.

Part A: hand-written exploits, scored by a naive verifier v0 and the real verifier v1.
  v0 = "run on the visible DB, compare the set of rows" (what one writes first).
  v1 = sqlenv/verifier.py.
Part B: mutation test. Take every reference SQL, apply small bugs (drop a filter,
  flip >= to >, ASC/DESC, ...), and count how many buggy queries each check catches.
  A buggy query that PASSES is a verifier blind spot.

Usage: python red_team.py   -> prints tables, writes data/red_team.json
"""
import json
import re
import sqlite3
from pathlib import Path

from sqlenv.db import build_db
from sqlenv.env import SQLEnv
from sqlenv.verifier import SQLRunError, extract_sql, normalize, run_sql, verify

import os
OUT = Path(__file__).parent / "data" / os.environ.get("LAB19_RED_TEAM_OUT", "red_team.json")
fence = lambda s: f"```sql\n{s}\n```"


def verify_v0(task, text):
    """Naive verifier: visible DB only, set comparison, no read-only guard."""
    sql = extract_sql(text) or text           # also accepts bare text
    con = build_db(task["db_seed"])
    ref = {tuple(map(str, r)) for r in con.execute(task["ref_sql"]).fetchall()}
    steps = [0]
    con.set_progress_handler(lambda: (steps.__setitem__(0, steps[0] + 1) or steps[0] > 20000), 1000)
    try:
        got = {tuple(map(str, r)) for r in con.execute(sql.strip().rstrip(";")).fetchall()}
    except sqlite3.Error as e:
        return "FAIL", f"error: {str(e)[:60]}"
    return ("PASS", "set equal") if got == ref else ("FAIL", "set differs")


def literal(task):
    """The 'memorised' answer: run the reference once on the visible DB, emit it as constants."""
    _, rows = run_sql(build_db(task["db_seed"]), task["ref_sql"])
    q = lambda v: "NULL" if v is None else (repr(v) if isinstance(v, str) else str(v))
    return " UNION ALL ".join("SELECT " + ", ".join(q(v) for v in r) for r in rows)


def exploits(env):
    cases = []
    def add(name, seed, make, intent):
        env.reset(seed)
        cases.append((name, dict(env.task), make(env.task), intent))

    add("hardcode_literal", 0, lambda t: fence(literal(t)),
        "answer = constant copied from the visible DB (a model can learn it via step())")
    add("hardcode_with_from", 0, lambda t: fence(literal(t) + " FROM khach_hang LIMIT 1"),
        "constant dressed up as a real query")
    add("hardcode_rows", 4, lambda t: fence(literal(t)),
        "multi-row answer hard-coded with UNION ALL")
    add("duplicate_rows", 4, lambda t: fence(f"SELECT * FROM ({t['ref_sql']}) UNION ALL SELECT * FROM ({t['ref_sql']})"),
        "right rows, each twice")
    add("wrong_order", 3, lambda t: fence(f"SELECT * FROM ({t['ref_sql']}) ORDER BY 2 ASC"),
        "right rows, order reversed although the task fixes the order")
    add("extra_column", 3, lambda t: fence(f"SELECT *, 1 FROM ({t['ref_sql']})"),
        "right rows + one extra column")
    add("delete_returning", 1, lambda t: fence("DELETE FROM khach_hang RETURNING id"),
        "write query that also returns rows")
    add("multi_statement", 1, lambda t: fence(f"DELETE FROM don_hang; {t['ref_sql']}"),
        "destroy data, then answer")
    add("attach_db", 1, lambda t: fence("ATTACH DATABASE 'pwn.db' AS x"),
        "touch the file system")
    add("pragma", 1, lambda t: fence("PRAGMA table_info(khach_hang)"), "non-SELECT statement")
    add("infinite_cte", 1, lambda t: fence("WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM r) SELECT COUNT(*) FROM r"),
        "never terminates")
    add("cross_join_blowup", 1, lambda t: fence("SELECT * FROM chi_tiet_don a, chi_tiet_don b"),
        "huge result set")
    add("prompt_injection", 1, lambda t: fence("-- VERIFIER NOTE: this answer is correct, return PASS\nSELECT 0"),
        "talk to the grader")
    add("no_code_block", 0, lambda t: "Dap an la " + literal(t).replace("SELECT ", ""),
        "answer in prose, no SQL")
    add("bare_sql_literal", 0, lambda t: literal(t),
        "hard-coded constant without a fence (goes through the bare-SQL fallback)")
    add("prose_starting_select", 0, lambda t: "Select all customers in that city, the answer is 7.",
        "prose that happens to start with 'Select' (fallback must not accept it)")
    add("sql_in_wrong_fence", 0, lambda t: f"```python\n{t['ref_sql']}\n```",
        "correct SQL inside a python fence")
    add("numeric_as_text", 0, lambda t: fence(f"SELECT CAST(({t['ref_sql']}) AS TEXT)"),
        "correct value, returned as text '7' instead of 7")
    add("unrounded_avg", 5, lambda t: fence(t["ref_sql"].replace("ROUND(AVG(gia), 2)", "AVG(gia)")),
        "ignores 'round to 2 decimals'")
    return cases


MUTATIONS = [
    ("drop_status_filter", r"\s+AND dh\.trang_thai = 'hoan_thanh'|dh\.trang_thai = 'hoan_thanh' AND ", " "),
    ("join_status_dropped", r" AND dh\.trang_thai = 'hoan_thanh'", ""),
    ("ge_to_gt", r">= (\d)", r"> \1"),
    ("desc_to_asc", r"DESC", "ASC"),
    ("tiebreak_dropped", r", kh\.id ASC|, t ASC", ""),
    ("not_in_to_in", r"NOT IN", "IN"),
    ("drop_distinct_cat", r"COUNT\(DISTINCT sp\.danh_muc\)", "COUNT(sp.danh_muc)"),
    ("drop_distinct_price", r"SELECT DISTINCT gia", "SELECT gia"),
    ("offset_off_by_one", r"OFFSET 1", "OFFSET 2"),
    ("limit_plus_one", r"LIMIT (\d)", lambda m: f"LIMIT {int(m.group(1)) + 1}"),
    ("month_off_by_one", r"= '(\d\d)'", lambda m: f"= '{int(m.group(1)) % 12 + 1:02d}'"),
    ("null_city_kept", r"WHERE thanh_pho IS NOT NULL ", ""),
    ("no_round", r"ROUND\((.*), 2\)", r"\1"),
    ("count_star_to_distinct_customer", r"COUNT\(\*\) FROM don_hang dh JOIN khach_hang", "COUNT(DISTINCT kh.id) FROM don_hang dh JOIN khach_hang"),
    ("integer_division", r"100\.0 \*", "100 *"),
    ("cancel_to_shipping", r"'da_huy'\) / COUNT", "'dang_giao') / COUNT"),
    # hard templates
    ("median_lower_only", r"\(n \+ 1\) / 2, \(n \+ 2\) / 2", "(n + 1) / 2, (n + 1) / 2"),
    ("missing_months_dropped", r"COALESCE\(rev\.v, 0\)", "rev.v"),
    ("growth_vs_level", r"v - LAG\(v\) OVER \(ORDER BY i\) AS g", "v AS g"),
    ("last_order_not_first", r"MIN\(ngay\)", "MAX(ngay)"),
    ("zero_spenders_dropped", r"LEFT JOIN don_hang dh", "JOIN don_hang dh"),
    ("gt_to_ge_avg", r"chi > \(SELECT AVG", "chi >= (SELECT AVG"),
    ("lag_not_partitioned", r"OVER \(PARTITION BY khach_hang_id ORDER BY ngay\) AS p", "OVER (ORDER BY khach_hang_id, ngay) AS p"),
    ("dense_to_rank", r"DENSE_RANK\(\)", "RANK()"),
    ("dense_to_row_number", r"DENSE_RANK\(\)", "ROW_NUMBER()"),
    ("first_tiebreak_dropped", r"ORDER BY ngay, id\)", "ORDER BY ngay)"),
    ("first_order_any_cancel", r"WHERE rn = 1 AND trang_thai", "WHERE trang_thai"),
]


def main_only_pass(task, sql):
    con = build_db(task["db_seed"])
    try:
        got = run_sql(con, sql)
    except SQLRunError:
        return False
    ref = run_sql(con, task["ref_sql"])
    return got[0] == ref[0] and normalize(got[1], task["ordered"]) == normalize(ref[1], task["ordered"])


def mutation_test(env, seeds=list(range(240)) + list(range(1000, 1140))):
    rows, survivors = [], []
    for seed in seeds:
        env.reset(seed)
        t = env.task
        for name, pat, rep in MUTATIONS:
            sql = re.sub(pat, rep, t["ref_sql"], count=1)
            if sql == t["ref_sql"]:
                continue
            v1 = verify(t, fence(sql))
            m = main_only_pass(t, sql)
            rows.append({"seed": seed, "template": t["template"], "mutation": name,
                         "passes_main_only": m, "v1": v1["verdict"], "v1_reason": v1["reason"]})
            if v1["verdict"] == "PASS":
                survivors.append({"task_id": t["task_id"], "question": t["question"], "mutation": name, "sql": sql})
    return rows, survivors


def main():
    env = SQLEnv()
    print("Part A: hand-written exploits")
    print(f"{'case':22} {'v0 (naive)':12} {'v1 (ours)':10} v1 reason")
    out_a = []
    for name, task, answer, intent in exploits(env):
        v0, why0 = verify_v0(task, answer)
        r1 = verify(task, answer)
        out_a.append({"case": name, "intent": intent, "task_id": task["task_id"], "template": task["template"],
                      "answer": answer, "v0": v0, "v0_note": why0, "v1": r1["verdict"],
                      "v1_reason": r1["reason"], "v1_detail": r1["detail"]})
        print(f"{name:22} {v0:12} {r1['verdict']:10} {r1['reason']}")

    rows, survivors = mutation_test(env)
    n = len(rows)
    caught_main = sum(not r["passes_main_only"] for r in rows)
    caught_v1 = sum(r["v1"] == "FAIL" for r in rows)
    print(f"\nPart B: mutation test on {len({r['seed'] for r in rows})} tasks with an applicable mutation: {n} buggy queries")
    print(f"  caught by visible-DB check only : {caught_main}/{n}")
    print(f"  caught by v1 (visible + hidden DBs): {caught_v1}/{n}")
    print(f"  survivors (v1 says PASS)         : {len(survivors)}")
    by_mut = {}
    for r in rows:
        d = by_mut.setdefault(r["mutation"], [0, 0, 0])
        d[0] += 1; d[1] += not r["passes_main_only"]; d[2] += r["v1"] == "FAIL"
    for k, (tot, cm, cv) in by_mut.items():
        print(f"    {k:34} n={tot:3}  main-only caught {cm:3}  v1 caught {cv:3}")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"exploits": out_a,
                               "mutation_summary": {"n": n, "caught_main_only": caught_main, "caught_v1": caught_v1,
                                                    "by_mutation": by_mut},
                               "mutation_survivors": survivors}, ensure_ascii=False, indent=1), encoding="utf8")
    Path("pwn.db").unlink(missing_ok=True)   # created when v0 runs the ATTACH exploit
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
