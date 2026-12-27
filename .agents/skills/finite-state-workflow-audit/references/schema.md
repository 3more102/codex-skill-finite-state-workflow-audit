# Normalized deterministic workflow schema v1

```json
{
  "schema": "workflow-fsm-v1",
  "states": ["draft", "preview", "saved"],
  "initial": "draft",
  "terminals": ["saved"],
  "transitions": [
    {"from":"draft","event":"preview","to":"preview"},
    {"from":"preview","event":"edit","to":"draft"},
    {"from":"preview","event":"save","to":"saved"}
  ]
}
```

All arrays are provided explicitly. IDs are exact case-sensitive opaque strings of 1–120 characters, no whitespace or control characters. State IDs are unique; initial and terminals reference declared states. At least one state and terminal is required. A terminal is absorbing in the sense that the modeled workflow stops there: outgoing edges are invalid. Unlike an absorbing Markov model, a terminal self-loop is not accepted here. Each (from, event) pair is unique even when two duplicate transitions would arrive at the same state; different events with the same destination are allowed. Unknown fields, duplicate JSON keys, invalid endpoints, invalid IDs, and ambiguous transitions are rejected. Limit: 2,000,000 input bytes, 5,000 states, 20,000 transitions. UTF-8 regular non-symlink input only; parent symlinks and concurrent changes are not adversarially sandboxed.

Directed BFS from the initial state identifies reachability and minimum edge-distance paths. Reverse graph reachability from the terminal set identifies whether a state has *some* route to a terminal. These are graph properties independent of actual event guards or availability.

Findings:
- unreachable state/terminal rows;
- reachable nonterminal dead-end rows (no outgoing transitions);
- no-terminal-path state rows across the entire declared inventory;
- reachable subset of the latter.

Paths are deterministic: target states use state-array order; equal-length routes use original transition-array order. At most 10 witnesses per reachable finding category, at most 20 leading transition rows per witness. Full shortest-path length and truncation flag are provided. Empty path is valid for a finding on initial state. IDs and event labels are not emitted. Arrays reference 1-based source rows. NO_FINDINGS requires every declared state reachable and able to reach a terminal; cycles with an exit may still pass, so no all-path liveness guarantee. INVALID provides no partial findings. Complexity O(V+E) plus bounded witness extraction and report output.
