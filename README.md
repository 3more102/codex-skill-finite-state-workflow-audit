# Finite-State Workflow Audit — Codex skill

Analyze explicit deterministic event-driven workflow models offline. Discover unlinked states, reachable dead ends and states from which no declared terminal can be reached. Investigate defects with bounded shortest-path witnesses instead of changing or running software.

## Install and run

Copy the complete `.agents/skills/finite-state-workflow-audit` folder to the matching `.agents/skills/` directory in the target Codex project. Select with `$finite-state-workflow-audit` and provide the normalized JSON. Python 3.9+; standard library only.

```sh
python3 .agents/skills/finite-state-workflow-audit/scripts/audit.py examples/editor-pass.json
python3 .agents/skills/finite-state-workflow-audit/scripts/audit.py examples/editor-findings.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Examples model an invented document editor. First exits 0 (NO_FINDINGS); second exits 1 (FINDINGS). Invalid model exits 2. See [schema](.agents/skills/finite-state-workflow-audit/references/schema.md) for exact input and witness definitions.

A route to a terminal may exist even if other event sequences loop forever. This does not prove total termination, correctness, event guard feasibility, or runtime behavior, nor does it inspect or execute actual applications. No live Codex invocation was tested; evidence covers the local executable and official skill validator.
