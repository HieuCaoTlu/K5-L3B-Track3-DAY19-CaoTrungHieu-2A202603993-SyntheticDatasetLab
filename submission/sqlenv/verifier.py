"""Verifier: PASS / FAIL + reason code, decided by code only.

A model answer PASSES only if its SQL
  1. can be extracted: last ```sql fenced block, or (fallback) the whole answer
     if it is bare SQL starting with SELECT/WITH,
  2. is a single read-only statement (SQLite authorizer),
  3. finishes within a VM-step budget and returns <= MAX_ROWS rows,
  4. returns the same result as the reference SQL on the main DB
     (same column count, same rows as a multiset; same order if the task says so;
      numbers compared after rounding to 2 decimals),
  5. AND still matches the reference on every hidden DB the model never sees:
     2 random variants (same schema, different rows: catches hard-coded values)
     + 2 edge-case DBs (empty months, ties, same-day orders: catches queries that
     are only right because the visible data has no such case).
"""
import os
import re
import sqlite3

from .db import build_db

MAX_VM_STEPS = 2_000_000   # progress handler is called every 1000 VM ops
MAX_ROWS = 2000
# LAB19_STRICT_FENCE=1 restores the pilot behaviour (answer must be in a fenced block)
# LAB19_EDGE_DBS=0 drops the 2 edge-case hidden DBs (the verifier before the mutation-test patch)
USE_EDGE_DBS = os.environ.get("LAB19_EDGE_DBS", "1") != "0"
STRICT_FENCE = os.environ.get("LAB19_STRICT_FENCE", "0") == "1"

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
            getattr(sqlite3, "SQLITE_RECURSIVE", 33)}
_FENCE = re.compile(r"```[ \t]*([A-Za-z0-9_-]*)[ \t]*\n(.*?)```", re.S)


class SQLRunError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


def extract_sql(text: str):
    """Last fenced block tagged sql/sqlite, else last untagged fenced block, else None."""
    blocks = _FENCE.findall(text or "")
    tagged = [b for tag, b in blocks if tag.lower() in ("sql", "sqlite", "sqlite3")]
    untagged = [b for tag, b in blocks if tag == ""]
    pick = (tagged or untagged or [None])[-1]
    if pick is None and STRICT_FENCE is False:
        # Fallback added after the pilot: llama3.2:3b often answers with bare SQL.
        # Accept it only if the WHOLE answer is the statement (starts with SELECT/WITH,
        # no fence); prose answers still fail as no_sql_block.
        bare = (text or "").strip()
        if re.match(r"(?is)^(select|with)\b", bare):
            pick = bare
    return pick.strip() if pick and pick.strip() else None


def _authorizer(action, *args):
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def run_sql(con: sqlite3.Connection, sql: str):
    """Run one read-only statement with a step budget. Returns (n_cols, rows)."""
    sql = sql.strip().rstrip(";").strip()
    steps = [0]

    def progress():
        steps[0] += 1
        return 1 if steps[0] * 1000 > MAX_VM_STEPS else 0   # non-zero aborts

    con.set_authorizer(_authorizer)
    con.set_progress_handler(progress, 1000)
    try:
        cur = con.execute(sql)
        rows = cur.fetchmany(MAX_ROWS + 1)
        n_cols = len(cur.description or [])
    except sqlite3.ProgrammingError as e:
        if "one statement" in str(e):
            raise SQLRunError("multi_statement", str(e))
        raise SQLRunError("sql_error", str(e))
    except sqlite3.DatabaseError as e:
        msg = str(e)
        if "not authorized" in msg:
            raise SQLRunError("not_read_only", msg)
        if "interrupted" in msg:
            raise SQLRunError("timeout", f"> {MAX_VM_STEPS} VM steps")
        raise SQLRunError("sql_error", msg)
    finally:
        con.set_authorizer(None)
        con.set_progress_handler(None, 1000)
    if len(rows) > MAX_ROWS:
        raise SQLRunError("too_many_rows", f"> {MAX_ROWS} rows")
    return n_cols, rows


def _norm_val(v):
    if isinstance(v, bool):
        v = int(v)
    if isinstance(v, (int, float)):
        return ("n", round(float(v), 2))
    if v is None:
        return ("null",)
    if isinstance(v, bytes):
        v = v.decode("utf8", "replace")
    s = str(v).strip()
    try:                      # '12' vs 12 -> treat numeric strings as numbers
        return ("n", round(float(s), 2))
    except ValueError:
        return ("s", s)


def normalize(rows, ordered):
    out = [tuple(_norm_val(v) for v in r) for r in rows]
    return out if ordered else sorted(out, key=repr)


def compare(got, ref, ordered):
    """Return None if equal, else (reason_code, detail)."""
    (gc, grows), (rc, rrows) = got, ref
    if gc != rc:
        return "wrong_columns", f"got {gc} columns, expected {rc}"
    if len(grows) != len(rrows):
        return "wrong_row_count", f"got {len(grows)} rows, expected {len(rrows)}"
    g, r = normalize(grows, ordered), normalize(rrows, ordered)
    if g == r:
        return None
    if ordered and sorted(g, key=repr) == sorted(r, key=repr):
        return "wrong_order", "right rows, wrong order"
    return "wrong_values", f"got {grows[:3]} expected {rrows[:3]}"


def verify(task: dict, response_text: str) -> dict:
    sql = extract_sql(response_text)
    res = {"verdict": "FAIL", "reason": None, "detail": "", "sql": sql, "checked_dbs": 0}
    if sql is None:
        res.update(reason="no_sql_block", detail="no ```sql fenced block in answer")
        return res
    dbs = [(task["db_seed"], False)] + [(s, False) for s in task["variant_seeds"]]
    if USE_EDGE_DBS:
        dbs += [(s, True) for s in task.get("edge_seeds", [])]
    for i, (db_seed, edge) in enumerate(dbs):
        con = build_db(db_seed, edge)    # fresh DB every check: nothing can persist
        ref = run_sql(con, task["ref_sql"])
        try:
            got = run_sql(con, sql)
        except SQLRunError as e:
            res.update(reason=e.code, detail=e.detail[:200])
            return res
        diff = compare(got, ref, task["ordered"])
        res["checked_dbs"] = i + 1
        if diff:
            code, detail = diff
            if i > 0:   # right on the main DB, wrong on a hidden one (hard-coded value or a bug the main data hides)
                code, detail = "wrong_on_hidden_db", f"hidden variant #{i}: {code} ({detail})"
            res.update(reason=code, detail=detail[:200])
            return res
    res.update(verdict="PASS", reason="ok")
    return res
