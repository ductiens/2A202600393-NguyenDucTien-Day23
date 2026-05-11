"""Node skeletons for the LangGraph workflow.

Each function should be small, testable, and return a partial state update. Avoid mutating the
input state in place.
"""

from __future__ import annotations

import re
from typing import Any

from .state import AgentState, ApprovalDecision, Route, make_event


def intake_node(state: AgentState) -> dict:
    """Normalize raw query into state fields.

    """
    raw_query = state.get("query", "")
    query = " ".join(raw_query.strip().split())
    query_lower = query.lower()
    has_email = bool(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", query))
    has_phone = bool(re.search(r"\b(?:\+?\d[\d\-\s]{7,}\d)\b", query))
    return {
        "query": query,
        "messages": [f"intake:{query[:40]}"],
        "events": [
            make_event(
                "intake",
                "completed",
                "query normalized",
                query_len=len(query),
                lowercase_preview=query_lower[:40],
                pii_email_detected=has_email,
                pii_phone_detected=has_phone,
            )
        ],
    }


def classify_node(state: AgentState) -> dict:
    """Classify the query into a route.

    Required routes: simple, tool, missing_info, risky, error.
    """
    query = state.get("query", "").lower()
    clean_words = re.findall(r"\b[a-z0-9']+\b", query)
    word_set = set(clean_words)

    risky_keywords = {"refund", "delete", "send", "cancel", "remove", "revoke"}
    tool_keywords = {"status", "order", "lookup", "check", "track", "find", "search"}
    error_keywords = {"timeout", "fail", "failure", "error", "crash", "unavailable"}
    pronouns = {"it", "this", "that", "thing"}

    route = Route.SIMPLE
    risk_level = "low"
    if word_set.intersection(risky_keywords):
        route = Route.RISKY
        risk_level = "high"
    elif word_set.intersection(tool_keywords):
        route = Route.TOOL
    elif len(clean_words) < 5 and bool(word_set.intersection(pronouns)):
        route = Route.MISSING_INFO
    elif word_set.intersection(error_keywords):
        route = Route.ERROR
    return {
        "route": route.value,
        "risk_level": risk_level,
        "events": [make_event("classify", "completed", f"route={route.value}")],
    }


def ask_clarification_node(state: AgentState) -> dict:
    """Ask for missing information instead of hallucinating.

    """
    query = state.get("query", "")
    if "order" in query.lower():
        question = "Please share your order id and the issue details so I can help."
    else:
        question = "Please provide missing context: what failed, for which account/order, and expected result."
    return {
        "pending_question": question,
        "final_answer": question,
        "events": [make_event("clarify", "completed", "missing information requested")],
    }


def tool_node(state: AgentState) -> dict:
    """Call a mock tool.

    Simulates transient failures for error-route scenarios to demonstrate retry loops.
    """
    attempt = int(state.get("attempt", 0))
    scenario_id = str(state.get("scenario_id", "unknown"))
    route = str(state.get("route", ""))
    should_retry = route == Route.ERROR.value
    result_payload: dict[str, Any]
    if should_retry and attempt < 2:
        result_payload = {
            "status": "error",
            "error_code": "TRANSIENT_TIMEOUT",
            "attempt": attempt,
            "scenario_id": scenario_id,
        }
    else:
        result_payload = {
            "status": "ok",
            "data": f"mock-tool-result for scenario={scenario_id}",
            "attempt": attempt,
            "scenario_id": scenario_id,
        }
    result = str(result_payload)
    return {
        "tool_results": [result],
        "events": [
            make_event(
                "tool",
                "completed",
                f"tool executed attempt={attempt}",
                idempotency_key=f"{scenario_id}:attempt:{attempt}",
                status=result_payload["status"],
            )
        ],
    }


def risky_action_node(state: AgentState) -> dict:
    """Prepare a risky action for approval.

    """
    query = state.get("query", "")
    route = state.get("route", "")
    risk_level = state.get("risk_level", "high")
    return {
        "proposed_action": (
            "Proposed action requires approval: "
            f"route={route}, risk={risk_level}, query='{query[:80]}'"
        ),
        "events": [
            make_event(
                "risky_action",
                "pending_approval",
                "approval required",
                reason="high impact action (refund/delete/send/cancel)",
            )
        ],
    }


def approval_node(state: AgentState) -> dict:
    """Human approval step with optional LangGraph interrupt().

    Set LANGGRAPH_INTERRUPT=true to use real interrupt() for HITL demos.
    Default uses mock decision so tests and CI run offline.

    """
    import os

    if os.getenv("LANGGRAPH_INTERRUPT", "").lower() == "true":
        from langgraph.types import interrupt

        value = interrupt({
            "proposed_action": state.get("proposed_action"),
            "risk_level": state.get("risk_level"),
        })
        if isinstance(value, dict):
            status = str(value.get("decision", "approve")).lower()
            if status in {"reject", "rejected", "deny"}:
                decision = ApprovalDecision(approved=False, comment=str(value.get("comment", "rejected by reviewer")))
            elif status in {"edit", "needs_edit"}:
                decision = ApprovalDecision(approved=False, comment=str(value.get("comment", "changes requested before execution")))
            else:
                decision = ApprovalDecision(**value)
        else:
            decision = ApprovalDecision(approved=bool(value))
    else:
        decision = ApprovalDecision(approved=True, comment="mock approval for lab")
    return {
        "approval": decision.model_dump(),
        "events": [make_event("approval", "completed", f"approved={decision.approved}")],
    }


def retry_or_fallback_node(state: AgentState) -> dict:
    """Record a retry attempt or fallback decision.

    """
    attempt = int(state.get("attempt", 0)) + 1
    backoff_seconds = min(2 ** max(0, attempt - 1), 8)
    errors = [f"transient failure attempt={attempt} backoff={backoff_seconds}s"]
    return {
        "attempt": attempt,
        "errors": errors,
        "events": [
            make_event(
                "retry",
                "completed",
                "retry attempt recorded",
                attempt=attempt,
                backoff_seconds=backoff_seconds,
            )
        ],
    }


def answer_node(state: AgentState) -> dict:
    """Produce a final response.

    """
    approval = state.get("approval") or {}
    approval_note = ""
    if approval:
        approval_note = f" approval={approval.get('approved')}"
    if state.get("tool_results"):
        answer = f"I found: {state['tool_results'][-1]}.{approval_note}".strip()
    else:
        answer = "This is a safe mock answer. Replace with your agent response."
    return {
        "final_answer": answer,
        "events": [make_event("answer", "completed", "answer generated")],
    }


def evaluate_node(state: AgentState) -> dict:
    """Evaluate tool results - the 'done?' check that enables retry loops."""
    tool_results = state.get("tool_results", [])
    latest = tool_results[-1] if tool_results else ""
    latest_lower = latest.lower()
    if "'status': 'error'" in latest_lower or "\"status\": \"error\"" in latest_lower or "error" in latest_lower:
        return {
            "evaluation_result": "needs_retry",
            "events": [make_event("evaluate", "completed", "tool result indicates failure, retry needed")],
        }
    return {
        "evaluation_result": "success",
        "events": [make_event("evaluate", "completed", "tool result satisfactory")],
    }


def dead_letter_node(state: AgentState) -> dict:
    """Log unresolvable failures for manual review.

    Third layer of error strategy: retry -> fallback -> dead letter.
    """
    return {
        "final_answer": "Request could not be completed after maximum retry attempts. Logged for manual review.",
        "events": [make_event("dead_letter", "completed", f"max retries exceeded, attempt={state.get('attempt', 0)}")],
    }


def finalize_node(state: AgentState) -> dict:
    """Finalize the run and emit a final audit event."""
    return {"events": [make_event("finalize", "completed", "workflow finished")]}
