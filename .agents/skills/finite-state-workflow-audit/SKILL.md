---
name: finite-state-workflow-audit
description: Audit a caller-supplied deterministic finite-state workflow model for unreachable states, reachable nonterminal dead ends, and states with no route to any declared terminal, with bounded shortest-path evidence. Use for explicit normalized workflow inventories, not runtime behavior or temporal-logic verification.
---

# Finite-state workflow audit

Use the helper on a caller-selected model whose states, initial state, terminal states, and event transitions are explicitly declared. Read [schema](references/schema.md) for the normalized format. Don't infer omitted transitions, change the model to make findings disappear, or assume events are enabled in real software.

From the project root containing the installed skill, run:

`python3 .agents/skills/finite-state-workflow-audit/scripts/audit.py workflow.json`

Interpret NO_FINDINGS/0 as only the absence of listed graph defects. FINDINGS/1 identifies unreachable states, reachable nonterminal dead ends, and states with no graph path to a terminal. INVALID/2 means the model cannot be audited. Reports use 1-based source rows; investigate the transition path prefix and state row together. A prefix marked truncated is not a complete path.

A terminal route is existential: a valid route might exist while other event sequences loop forever. Do not claim all-path liveness, event availability, guard feasibility, probabilistic termination, or equivalence with actual software. The helper never executes transitions.
