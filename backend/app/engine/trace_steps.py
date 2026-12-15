"""Turns agent loop events into the trace steps shown under an answer.

Shared by chat turns (saved with the message, replayed in the Playground) and evaluations
(the trajectory of each attempt), so both read the same format.
"""

from typing import Any

from app.services.observability import get_telemetry_context, record_tool_span


def record_trace_event(recorded_steps: list[dict[str, Any]], evt: dict[str, Any]) -> None:
    """Appends or updates a trace step dictionary from an agent loop lifecycle event.

    Sub-agent events are recorded as ``children`` of the delegation step they belong to.

    Args:
        recorded_steps (list[dict[str, Any]]): Mutable list of trace steps to persist.
        evt (dict[str, Any]): Event payload emitted by run_agent_tool_loop.
    """
    evt_type = evt.get("type")
    if evt_type == "subagent_event" and isinstance(evt.get("event"), dict):
        parent = next(
            (step for step in reversed(recorded_steps) if step.get("callId") == evt.get("call_id")),
            None,
        )
        if parent is not None:
            record_trace_event(parent.setdefault("children", []), evt["event"])
    elif evt_type == "think_delta" and evt.get("delta"):
        delta = str(evt["delta"])
        if recorded_steps and recorded_steps[-1].get("type") == "think":
            recorded_steps[-1]["text"] = str(recorded_steps[-1].get("text") or "") + delta
        else:
            recorded_steps.append(
                {
                    "id": f"think-{len(recorded_steps)}",
                    "type": "think",
                    "name": "Reasoning",
                    "status": "done",
                    "text": delta,
                }
            )
    elif evt_type == "think" and evt.get("text"):
        recorded_steps.append(
            {
                "id": f"think-{len(recorded_steps)}",
                "type": "think",
                "name": "Reasoning",
                "status": "done",
                "text": str(evt["text"]),
            }
        )
    elif evt_type == "tool_start" and evt.get("tool_name"):
        recorded_steps.append(
            {
                "id": f"tool-{len(recorded_steps)}",
                "type": "tool",
                "name": str(evt["tool_name"]),
                "status": "running",
                "arguments": evt.get("arguments") or {},
                "callId": evt.get("call_id"),
            }
        )
    elif evt_type == "tool_end" and evt.get("tool_name"):
        tool_name = str(evt["tool_name"])
        call_id = evt.get("call_id")
        # [Parallel Calls] Match by call id first: two delegations share the same tool name
        started = next(
            (
                step
                for step in reversed(recorded_steps)
                if step.get("status") == "running"
                and (step.get("callId") == call_id if call_id else step.get("name") == tool_name)
            ),
            None,
        )
        # [Tracing] Single hook shared by sync and streaming turns for tool latency spans
        record_tool_span(
            get_telemetry_context(),
            tool_name,
            evt.get("latency_ms"),
            ok=evt.get("ok") is not False,
            arguments=started.get("arguments") if started else None,
            output=evt.get("output"),
            error=str(evt.get("output") or "") if evt.get("ok") is False else None,
        )
        for step in reversed(recorded_steps):
            same_call = step.get("callId") == call_id if call_id else step.get("name") == tool_name
            if same_call and step.get("status") == "running":
                step["status"] = "error" if evt.get("ok") is False else "done"
                step["latencyMs"] = evt.get("latency_ms")
                step["output"] = evt.get("output")
                return
        recorded_steps.append(
            {
                "id": f"tool-{len(recorded_steps)}",
                "type": "tool",
                "name": tool_name,
                "status": "error" if evt.get("ok") is False else "done",
                "latencyMs": evt.get("latency_ms"),
                "output": evt.get("output"),
                "callId": call_id,
            }
        )
