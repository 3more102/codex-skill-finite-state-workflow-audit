#!/usr/bin/env python3
"""Audit an explicitly declared finite-state workflow without executing it."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata

MAX_BYTES = 2_000_000
MAX_STATES = 5000
MAX_TRANSITIONS = 20000
MAX_WITNESSES = 10
MAX_PATH_EDGES = 20


class Invalid(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise Invalid("duplicate JSON field")
        obj[k] = v
    return obj


def reject_constant(_):
    raise Invalid("nonfinite JSON constant")


def load(path):
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        raise Invalid("expected regular non-symlink file")
    with p.open("rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise Invalid("expected regular file")
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Invalid("file exceeds size limit")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def fields(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names):
        raise Invalid("unexpected or missing fields")


def token(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 120 or
        any(c.isspace() or unicodedata.category(c) in ("Cc", "Cs") for c in value)):
        raise Invalid("invalid ID token")
    return value


def array(value, bound, nonempty=False):
    if not isinstance(value, list) or len(value) > bound or (nonempty and not value):
        raise Invalid("invalid array or size limit")
    return value


def model(doc):
    fields(doc, ("schema", "states", "initial", "terminals", "transitions"))
    if doc["schema"] != "workflow-fsm-v1":
        raise Invalid("unknown schema")
    state_rows = {}
    for i, s in enumerate(array(doc["states"], MAX_STATES, True), 1):
        s = token(s)
        if s in state_rows:
            raise Invalid("duplicate state")
        state_rows[s] = i
    initial = token(doc["initial"])
    if initial not in state_rows:
        raise Invalid("unknown initial state")
    terminal = set()
    for s in array(doc["terminals"], MAX_STATES, True):
        s = token(s)
        if s not in state_rows or s in terminal:
            raise Invalid("unknown or duplicate terminal")
        terminal.add(s)
    adj = {s: [] for s in state_rows}
    rev = {s: [] for s in state_rows}
    seen = set()
    for i, row in enumerate(array(doc["transitions"], MAX_TRANSITIONS), 1):
        fields(row, ("from", "event", "to"))
        a, event, b = map(token, (row["from"], row["event"], row["to"]))
        if a not in state_rows or b not in state_rows:
            raise Invalid("unknown transition endpoint")
        if a in terminal:
            raise Invalid("terminal has outgoing transition")
        key = (a, event)
        if key in seen:
            raise Invalid("duplicate or ambiguous state/event")
        seen.add(key)
        adj[a].append((b, i))
        rev[b].append(a)
    return state_rows, initial, terminal, adj, rev


def reach(initial, adj):
    parent = {initial: None}
    todo = deque([initial])
    while todo:
        s = todo.popleft()
        for nxt, edge in adj[s]:
            if nxt not in parent:
                parent[nxt] = (s, edge)
                todo.append(nxt)
    return parent


def reverse_reach(terminals, reverse):
    # Ordering doesn't affect the resulting set.
    seen = set(terminals)
    todo = deque(terminals)
    while todo:
        state = todo.popleft()
        for prev in reverse[state]:
            if prev not in seen:
                seen.add(prev)
                todo.append(prev)
    return seen


def witnesses(targets, parent, rows):
    result = []
    for target in targets[:MAX_WITNESSES]:
        edge_rows = []
        s = target
        while parent[s] is not None:
            s, edge = parent[s]
            edge_rows.append(edge)
        edge_rows.reverse()
        result.append({"state_row": rows[target], "shortest_path_length": len(edge_rows),
                       "transition_row_prefix": edge_rows[:MAX_PATH_EDGES],
                       "prefix_truncated": len(edge_rows) > MAX_PATH_EDGES})
    return {"reported": len(result), "omitted": len(targets)-len(result), "paths": result}


def audit(doc):
    rows, initial, terminals, adj, reverse = model(doc)
    parent = reach(initial, adj)
    reachable = set(parent)
    can_finish = reverse_reach(terminals, reverse)
    dead = [s for s in rows if s in reachable and s not in terminals and not adj[s]]
    stranded = [s for s in rows if s not in can_finish]
    reachable_stranded = [s for s in stranded if s in reachable]
    unreachable = [s for s in rows if s not in reachable]
    unreachable_terminals = [s for s in unreachable if s in terminals]
    result = {
        "status": "FINDINGS" if unreachable or stranded else "NO_FINDINGS",
        "state_count": len(rows), "transition_count": len(doc["transitions"]),
        "initial_state_row": rows[initial], "terminal_count": len(terminals),
        "reachable_count": len(reachable),
        "reachable_terminal_count": len(reachable & terminals),
        "unreachable_state_rows": [rows[s] for s in unreachable],
        "unreachable_terminal_rows": [rows[s] for s in unreachable_terminals],
        "reachable_nonterminal_dead_end_rows": [rows[s] for s in dead],
        "no_terminal_path_state_rows": [rows[s] for s in stranded],
        "reachable_no_terminal_path_rows": [rows[s] for s in reachable_stranded],
        "dead_end_witnesses": witnesses(dead, parent, rows),
        "no_terminal_path_witnesses": witnesses(reachable_stranded, parent, rows),
        "scope": "existential graph reachability only; not all-path liveness"
    }
    return result, int(result["status"] == "FINDINGS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="explicit normalized workflow JSON")
    args = parser.parse_args()
    try:
        result, code = audit(load(args.workflow))
    except (OSError, UnicodeError, ValueError, RecursionError, OverflowError):
        result, code = {"status": "INVALID", "reason": "malformed, ambiguous, unsupported or unreadable model"}, 2
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
