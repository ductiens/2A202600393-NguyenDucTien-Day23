# Day 08 Lab Report

## 1. Team / student

- Name: Nguyễn Đức Tiến
- Repo/commit: https://github.com/ductiens/2A202600393-NguyenDucTien-Day23
- Date: 11/5/2026

## 2. Architecture

The workflow is built as a LangGraph state machine:

- `intake -> classify`
- conditional branch:
  - `simple -> answer -> finalize`
  - `tool -> tool -> evaluate -> (answer or retry loop)`
  - `missing_info -> clarify -> finalize`
  - `risky -> risky_action -> approval -> tool -> evaluate -> answer`
  - `error -> retry -> tool -> evaluate -> (retry or answer)`
- retry exhaustion: `retry -> dead_letter -> finalize`

Design goals:
- Explicit state transitions with bounded retries (`attempt < max_attempts`)
- Human approval for risky operations before tool execution
- Append-only event/error history for observability and grading evidence

### Architecture Diagram

![LangGraph Workflow Diagram](./graph.png)

_Source graph definition: `reports/graph.mmd`_

## 3. State schema

| Field | Reducer | Why |
|---|---|---|
| messages | append | audit trail of node decisions |
| tool_results | append | preserve each tool execution across retries |
| errors | append | maintain retry/dead-letter diagnostics |
| events | append | scenario-level observability and grading evidence |
| route | overwrite | latest route only |
| attempt | overwrite | current retry counter |
| final_answer | overwrite | final user-facing output |
| approval | overwrite | latest approval decision |

## 4. Scenario results

- Total scenarios: 7
- Success rate: 100.00%
- Average nodes visited: 13.14
- Total retries: 8
- Total interrupts: 4
- Resume success: True

| Scenario | Expected route | Actual route | Success | Retries | Interrupts |
|---|---|---|---:|---:|---:|
| S01_simple | simple | simple | yes | 0 | 0 |
| S02_tool | tool | tool | yes | 0 | 0 |
| S03_missing | missing_info | missing_info | yes | 0 | 0 |
| S04_risky | risky | risky | yes | 0 | 2 |
| S05_error | error | error | yes | 6 | 0 |
| S06_delete | risky | risky | yes | 0 | 2 |
| S07_dead_letter | error | error | yes | 2 | 0 |

## 5. Failure analysis

1. Retry or tool failure:
The evaluate node marks transient tool responses as `needs_retry`. Retry increments `attempt`, adds diagnostics to `errors`, and routes to dead-letter once `attempt >= max_attempts`.

2. Risky action without approval:
Risky routes always pass through `approval`. If not approved, flow does not execute tool actions and redirects to clarification instead of performing high-impact operations.

## 6. Persistence / recovery evidence

The project supports `memory` checkpointer by default and `sqlite` checkpointer for persistence extension. Each run uses a unique `thread_id` (`thread-<scenario_id>`) for checkpoint/thread isolation.
Detailed checkpoint evidence can be generated via CLI and saved to `reports/persistence_evidence.md`.

## 7. Extension work

- Implemented SQLite checkpointer path (`SqliteSaver` with WAL mode).
- Added richer observability metadata in events (attempt, backoff, idempotency key).
- Added structured tool result/evaluation pattern to support retry analysis.
- Exported graph diagram as Mermaid evidence: `reports/graph.mmd`.
- Added checkpoint history evidence artifact: `reports/persistence_evidence.md`.

## 8. Improvement plan

If one more day is available:

1. Replace keyword routing/evaluation heuristics with LLM structured classification + judge prompts.
2. Add true interrupt/resume demo with UI for approval decisions.
3. Add latency metrics and per-node timing for performance tuning.
4. Add integration tests for unknown route fallback and approval edit/reject branches.
