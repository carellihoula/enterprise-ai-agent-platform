"""Breaks the context sent with a chat turn into the parts users can inspect.

The chat endpoint assembles the model input from several sources (agent instructions, tool
schemas, long-term memories, recent tool results, the rolling summary, the working state and
the recent messages). This module measures each part of what was actually sent, so the
conversation's Context panel can show how full the context is and why.
"""

from typing import Any

from app.engine.short_term_memory import (
    PROMPT_BUDGET_TOKENS,
    estimate_message_tokens,
    estimate_tools_tokens,
)
from app.providers.llm.base import ChatMessage, MessageRole

# [Payload Size] Long blocks are previewed, not stored whole, to keep sessions light
_MAX_TEXT_CHARS = 4000

# [Markers] Blocks injected as system messages, recognized by their opening tag
_SYSTEM_BLOCKS: dict[str, tuple[str, str]] = {
    "<long_term_memory>": ("memories", "Long-term memories"),
    "<recent_tool_results>": ("tool_results", "Recent tool results"),
    "<conversation_summary>": ("summary", "Summary of older messages"),
    "<working_state>": ("working_state", "Working state"),
}


def _preview(text: str) -> str:
    """Cuts a block to the stored preview length.

    Args:
        text (str): Full block text.

    Returns:
        str: The text, ending with an ellipsis when it was cut.
    """
    return text if len(text) <= _MAX_TEXT_CHARS else f"{text[:_MAX_TEXT_CHARS]}…"


def _tool_name(tool: Any) -> str:
    """Reads a bound tool's name, whatever its wrapper type.

    Args:
        tool (Any): LangChain tool or schema dictionary.

    Returns:
        str: The tool name, or "tool" when it has none.
    """
    if isinstance(tool, dict):
        return str(tool.get("name") or tool.get("function", {}).get("name") or "tool")
    return str(getattr(tool, "name", "tool"))


def _added_part(before: str | None, after: str | None) -> str:
    """Returns what a catalog step appended to the system prompt.

    Args:
        before (str | None): Prompt before the step.
        after (str | None): Prompt after the step.

    Returns:
        str: The appended text, or an empty string when nothing was added.
    """
    base = (before or "").strip()
    full = (after or "").strip()
    return full[len(base) :].strip() if full.startswith(base) else ""


def build_context_snapshot(
    *,
    base_prompt: str | None,
    prompt_with_skills: str | None,
    system_prompt: str | None,
    tools: list[Any] | None,
    full_messages: list[ChatMessage],
    request_count: int,
    memories: list[Any],
    history_budget: int,
    max_output_tokens: int | None,
    total_messages: int,
    summary_message_count: int,
    context_start: int,
    model_name: str | None,
    captured_at: str,
    budget_tokens: int = PROMPT_BUDGET_TOKENS,
    context_window: int | None = None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Measures each part of the context sent with a turn.

    Token counts are first estimated; `texts` lets a background task replace them with the
    model's own tokenizer counts (see `app.services.session_context`).

    Args:
        base_prompt (str | None): Agent instructions alone.
        prompt_with_skills (str | None): Instructions followed by the skills catalog.
        system_prompt (str | None): Full system prompt, sub-agent catalog included.
        tools (list[Any] | None): Tools bound to the model for the turn.
        full_messages (list[ChatMessage]): Messages sent, system blocks included.
        request_count (int): Number of trailing messages that are the new question.
        memories (list[Any]): Long-term memories retrieved for the question.
        history_budget (int): Token budget left for past messages.
        max_output_tokens (int | None): Requested answer length.
        total_messages (int): Messages stored in the conversation before this turn.
        summary_message_count (int): Earliest messages folded into the summary.
        context_start (int): Earliest messages the user cleared from the context.
        model_name (str | None): Model answering the turn.
        captured_at (str): ISO timestamp of the turn, to match its recorded LLM call.
        budget_tokens (int, optional): Prompt size older messages are summarized at.
        context_window (int | None, optional): The model's context window, when known.

    Returns:
        tuple[dict[str, Any], dict[str, str]]: The JSON-serializable snapshot, and the full text
            of each measured section keyed like the sections.
    """
    sections: list[dict[str, Any]] = []
    texts: dict[str, str] = {}

    def add(key: str, label: str, body: str, **extra: Any) -> None:
        """Appends a text section with its estimated size.

        Args:
            key (str): Section key.
            label (str): Label shown to users.
            body (str): Full text the agent received.
            **extra (Any): Additional section fields (items, preview text).
        """
        texts[key] = body
        sections.append(
            {"key": key, "label": label, "tokens": estimate_message_tokens(body), **extra}
        )

    instructions = (base_prompt or "").strip()
    if instructions:
        add("instructions", "System prompt", instructions, text=_preview(instructions))
    skills = _added_part(base_prompt, prompt_with_skills)
    if skills:
        add("skills", "Skills", skills, text=_preview(skills))
    subagents = _added_part(prompt_with_skills, system_prompt)
    if subagents:
        add("subagents", "Sub-agents", subagents, text=_preview(subagents))
    tool_list = tools or []
    if tool_list:
        sections.append(
            {
                "key": "tools",
                "label": "Tools",
                "tokens": estimate_tools_tokens(tool_list),
                "items": [{"name": _tool_name(t)} for t in tool_list],
            }
        )

    split = max(0, len(full_messages) - request_count)
    history: list[ChatMessage] = []
    for msg in full_messages[:split]:
        content = msg.content or ""
        marker = next((m for m in _SYSTEM_BLOCKS if content.startswith(m)), None)
        if msg.role == MessageRole.SYSTEM and marker:
            key, label = _SYSTEM_BLOCKS[marker]
            extra: dict[str, Any] = {"text": _preview(content)}
            if key == "memories":
                extra["items"] = [
                    {
                        "id": str(mem.id),
                        "type": str(getattr(mem, "memory_type", "") or ""),
                        "content": str(mem.content),
                    }
                    for mem in memories
                ]
            add(key, label, content, **extra)
        elif msg.role != MessageRole.SYSTEM:
            history.append(msg)
    if history:
        add("history", "Messages", "\n\n".join(m.content or "" for m in history))
    add(
        "question",
        "New question and its files",
        "\n\n".join(m.content or "" for m in full_messages[split:]),
    )

    summarized = max(0, min(summary_message_count, total_messages) - context_start)
    sent = len(history)
    reserved_output = min(max_output_tokens or 4096, 8192)
    snapshot = {
        "model": model_name,
        "captured_at": captured_at,
        "counting": "estimated",
        "budget_tokens": budget_tokens,
        "context_window": context_window,
        "reserved_output_tokens": reserved_output,
        "history_budget_tokens": history_budget,
        "used_tokens": sum(int(s["tokens"]) for s in sections),
        "sections": sections,
        "messages": {
            "total": total_messages,
            "cleared": min(context_start, total_messages),
            "summarized": summarized,
            "sent": sent,
            "left_out": max(
                0, total_messages - min(context_start, total_messages) - summarized - sent
            ),
        },
        "outdated": False,
    }
    return snapshot, texts
