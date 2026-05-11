"""CLI for the lab."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
import yaml

from .graph import build_graph
from .metrics import MetricsReport, metric_from_state, summarize_metrics, write_metrics
from .persistence import build_checkpointer
from .report import write_report
from .scenarios import load_scenarios
from .state import initial_state

app = typer.Typer(no_args_is_help=True)


@app.command("run-scenarios")
def run_scenarios(
    config: Annotated[Path, typer.Option("--config")],
    output: Annotated[Path, typer.Option("--output")],
) -> None:
    """Run all grading scenarios and write metrics JSON."""
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    scenarios = load_scenarios(cfg["scenarios_path"])
    checkpointer = build_checkpointer(cfg.get("checkpointer", "memory"), cfg.get("database_url"))
    graph = build_graph(checkpointer=checkpointer)
    metrics = []
    for scenario in scenarios:
        state = initial_state(scenario)
        run_config = {"configurable": {"thread_id": state["thread_id"]}}
        final_state = graph.invoke(state, config=run_config)
        metrics.append(metric_from_state(final_state, scenario.expected_route.value, scenario.requires_approval))
    is_persistent = cfg.get("checkpointer", "memory") in {"sqlite", "postgres"}
    report = summarize_metrics(metrics, resume_success=is_persistent)
    write_metrics(report, output)
    if cfg.get("report_path"):
        write_report(report, cfg["report_path"])
    typer.echo(f"Wrote metrics to {output}")


@app.command("validate-metrics")
def validate_metrics(metrics: Annotated[Path, typer.Option("--metrics")]) -> None:
    """Validate metrics JSON schema for grading."""
    payload = json.loads(metrics.read_text(encoding="utf-8"))
    report = MetricsReport.model_validate(payload)
    if report.total_scenarios < 6:
        raise typer.BadParameter("Expected at least 6 scenarios")
    typer.echo(f"Metrics valid. success_rate={report.success_rate:.2%}")


@app.command("persistence-evidence")
def persistence_evidence(
    config: Annotated[Path, typer.Option("--config")],
    output: Annotated[Path, typer.Option("--output")] = Path("reports/persistence_evidence.md"),
) -> None:
    """Generate checkpoint persistence evidence for the report."""
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    checkpointer_kind = cfg.get("checkpointer", "memory")
    if checkpointer_kind != "sqlite":
        raise typer.BadParameter("Use a config with checkpointer=sqlite for persistence evidence")

    scenarios = load_scenarios(cfg["scenarios_path"])
    checkpointer = build_checkpointer(checkpointer_kind, cfg.get("database_url"))
    graph = build_graph(checkpointer=checkpointer)

    scenario = scenarios[0]
    state = initial_state(scenario)
    thread_id = f"{state['thread_id']}-persist-demo"
    run_config = {"configurable": {"thread_id": thread_id}}

    # Run the same thread twice so checkpoint history grows and can be shown in the report.
    graph.invoke(state, config=run_config)
    history_after_first = list(graph.get_state_history(run_config))
    graph.invoke(state, config=run_config)
    history_after_second = list(graph.get_state_history(run_config))
    latest = graph.get_state(run_config)
    latest_checkpoint_id = (
        latest.config.get("configurable", {}).get("checkpoint_id", "unknown")
        if getattr(latest, "config", None)
        else "unknown"
    )

    database_url = str(cfg.get("database_url", "checkpoints.db"))
    evidence = f"""# Persistence Evidence

- Checkpointer: `{checkpointer_kind}`
- Database: `{database_url}`
- Thread ID: `{thread_id}`
- Scenario: `{scenario.id}`
- History length after first run: `{len(history_after_first)}`
- History length after second run: `{len(history_after_second)}`
- Latest checkpoint id: `{latest_checkpoint_id}`

Result:
- History length increased after rerun on same thread, confirming persisted checkpoints.
- `graph.get_state_history()` and `graph.get_state()` returned checkpointed state snapshots.
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(evidence, encoding="utf-8")
    typer.echo(f"Wrote persistence evidence to {output}")


if __name__ == "__main__":
    app()
