"""Report generation helper."""

from __future__ import annotations

from pathlib import Path

from .metrics import MetricsReport


def render_report_stub(metrics: MetricsReport) -> str:
    """Render a submission-ready markdown report from metrics."""
    scenario_rows = []
    for item in metrics.scenario_metrics:
        scenario_rows.append(
            "| {scenario} | {expected} | {actual} | {success} | {retries} | {interrupts} |".format(
                scenario=item.scenario_id,
                expected=item.expected_route,
                actual=item.actual_route or "n/a",
                success="yes" if item.success else "no",
                retries=item.retry_count,
                interrupts=item.interrupt_count,
            )
        )
    scenario_table = "\n".join(scenario_rows) if scenario_rows else "| n/a | n/a | n/a | n/a | n/a | n/a |"

    # State schema summary is intentionally concise so students can extend details manually.
    state_table = """| Field | Reducer | Why |
|---|---|---|
| messages | append | audit trail of node decisions |
| tool_results | append | preserve each tool execution across retries |
| errors | append | maintain retry/dead-letter diagnostics |
| events | append | scenario-level observability and grading evidence |
| route | overwrite | latest route only |
| attempt | overwrite | current retry counter |
| final_answer | overwrite | final user-facing output |
| approval | overwrite | latest approval decision |"""

    return f"""# Day 08 Lab Report

## 1. Team / student

- Name: _(fill in)_
- Repo/commit: _(fill in)_
- Date: _(fill in)_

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

{state_table}

## 4. Scenario results

- Total scenarios: {metrics.total_scenarios}
- Success rate: {metrics.success_rate:.2%}
- Average nodes visited: {metrics.avg_nodes_visited:.2f}
- Total retries: {metrics.total_retries}
- Total interrupts: {metrics.total_interrupts}
- Resume success: {metrics.resume_success}

| Scenario | Expected route | Actual route | Success | Retries | Interrupts |
|---|---|---|---:|---:|---:|
{scenario_table}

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
"""


def write_report(metrics: MetricsReport, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report_stub(metrics), encoding="utf-8")
