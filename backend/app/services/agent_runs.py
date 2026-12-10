"""Durable agent runs: background execution, event log, live subscription, stop.

A chat turn runs as a background task owned by the backend, not by the HTTP request. Its
events are numbered and published at once to the subscribers of the same process, and stored
in batches (every ~150 ms) to limit writes. A client that disconnects can resume from
the last event it received; another backend instance follows the run through the stored
events. A stop request is a flag in the database, so it works from any instance.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.core.database import SessionLocal
from app.engine.run_clock import run_time_limit
from app.models.entities import current_utc_time
from app.models.runs import AgentRun, AgentRunEvent

logger = logging.getLogger(__name__)

RUNNING = "running"
_TOKEN_FLUSH_SECONDS = 0.15
_FLUSH_BATCH_SIZE = 50
_CANCEL_POLL_SECONDS = 1.0
_REMOTE_POLL_SECONDS = 0.4
_CHANNEL_GRACE_SECONDS = 60.0
_FINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "timed_out"})


@dataclass
class TurnState:
    """What a run produced so far, saved even when it stops early.

    Attributes:
        content (str): Answer text streamed so far.
        steps (list[dict[str, Any]]): Trace steps recorded so far.
    """

    content: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _Channel:
    """Live events of a run executing in this process."""

    events: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    finished: bool = False
    task: asyncio.Task[None] | None = None


_CHANNELS: dict[str, _Channel] = {}
_TASKS: set[asyncio.Task[None]] = set()


def _write_events(run_id: str, rows: list[tuple[int, dict[str, Any]]]) -> None:
    """Stores a batch of events in one transaction and moves the run's event counter.

    Args:
        run_id (str): Run UUID.
        rows (list[tuple[int, dict[str, Any]]]): ``(seq, payload)`` pairs, in order.
    """
    with SessionLocal() as db:
        db.add_all(AgentRunEvent(run_id=run_id, seq=seq, payload=payload) for seq, payload in rows)
        db.query(AgentRun).filter(AgentRun.id == run_id).update({"last_seq": rows[-1][0]})
        db.commit()


_STREAMING_TYPES = frozenset({"think_delta", "tool_preparing", "token"})


def _is_streaming_piece(payload: dict[str, Any]) -> bool:
    """Tells whether an event is a small piece of a stream (text, thinking, tool arguments).

    Args:
        payload (dict[str, Any]): Client event.

    Returns:
        bool: True for pieces whose storage can wait for the next batch.
    """
    if "delta_content" in payload:
        return True
    evt = payload.get("tool_event")
    if not isinstance(evt, dict):
        return False
    if evt.get("type") == "subagent_event" and isinstance(evt.get("event"), dict):
        evt = evt["event"]
    return evt.get("type") in _STREAMING_TYPES


class _RunWriter:
    """Numbers, publishes and stores the events of one run.

    Every event reaches live viewers at once; storage is batched (every ~150 ms or 50 events,
    and immediately for steps such as tool calls or approvals) to limit database writes.
    """

    def __init__(self, run_id: str, channel: _Channel) -> None:
        """Starts an empty event log.

        Args:
            run_id (str): Run UUID.
            channel (_Channel): Live channel of the run.
        """
        self._run_id = run_id
        self._channel = channel
        self._seq = 0
        self._pending: list[tuple[int, dict[str, Any]]] = []
        self._last_flush = time.monotonic()

    def flush(self) -> None:
        """Stores the events waiting for the next batch."""
        if self._pending:
            rows, self._pending = self._pending, []
            _write_events(self._run_id, rows)
        self._last_flush = time.monotonic()

    def emit(self, payload: dict[str, Any]) -> None:
        """Publishes one event live and queues it for storage.

        Args:
            payload (dict[str, Any]): Event sent to clients.
        """
        self._seq += 1
        self._pending.append((self._seq, payload))
        self._channel.events.append((self._seq, payload))
        self._channel.changed.set()
        self._channel.changed = asyncio.Event()
        if (
            not _is_streaming_piece(payload)
            or len(self._pending) >= _FLUSH_BATCH_SIZE
            or time.monotonic() - self._last_flush >= _TOKEN_FLUSH_SECONDS
        ):
            self.flush()


def _finish_run(run_id: str, status: str, error: str | None = None) -> None:
    """Marks a run as finished.

    Args:
        run_id (str): Run UUID.
        status (str): Final status.
        error (str | None): Failure message.
    """
    with SessionLocal() as db:
        db.query(AgentRun).filter(AgentRun.id == run_id).update(
            {"status": status, "error": error, "finished_at": current_utc_time()}
        )
        db.commit()


async def _watch_cancel(run_id: str, task: asyncio.Task[None]) -> None:
    """Cancels a run when a stop was requested from any backend instance.

    Args:
        run_id (str): Run UUID.
        task (asyncio.Task[None]): Task executing the run.
    """
    while not task.done():
        await asyncio.sleep(_CANCEL_POLL_SECONDS)
        with SessionLocal() as db:
            requested = db.query(AgentRun.cancel_requested).filter(AgentRun.id == run_id).scalar()
        if requested:
            task.cancel()
            return


ProduceEvents = Callable[[TurnState], AsyncGenerator[dict[str, Any], None]]
FinishTurn = Callable[[TurnState, str], Awaitable[None]]


async def _execute(
    run_id: str,
    produce: ProduceEvents,
    finish: FinishTurn,
    timeout_seconds: float,
    channel: _Channel,
) -> None:
    """Executes a run: streams its events, enforces its time limit, saves its result.

    Args:
        run_id (str): Run UUID.
        produce (ProduceEvents): Produces the client events of the turn.
        finish (FinishTurn): Saves the turn, given what was produced and the final status.
        timeout_seconds (float): Wall-clock limit.
        channel (_Channel): Live channel of the run.
    """
    writer = _RunWriter(run_id, channel)
    state = TurnState()
    status, error = "completed", None
    try:
        # [Human Time] Waiting for an approval pushes this deadline back
        async with run_time_limit(timeout_seconds):
            async for payload in produce(state):
                writer.emit(payload)
    except TimeoutError:
        status = "timed_out"
        error = f"The run stopped after its time limit ({int(timeout_seconds)} s)."
    except asyncio.CancelledError:
        status, error = "cancelled", "Stopped by the user."
    except Exception as exc:
        logger.error(f"[Run {run_id}] failed: {exc}", exc_info=True)
        status, error = "failed", str(exc)
    writer.flush()
    if error:
        writer.emit({"error": error, "status": status})
    try:
        # [Partial Results] A stopped or timed-out run still keeps what it produced
        await finish(state, status)
    except Exception as exc:
        logger.error(f"[Run {run_id}] could not save the turn: {exc}", exc_info=True)
    writer.emit({"done": True, "status": status})
    _finish_run(run_id, status, error)
    channel.finished = True
    channel.changed.set()


def start_run(
    *,
    workspace_id: str,
    user_id: str | None,
    session_id: str | None,
    agent_id: str | None,
    produce: ProduceEvents,
    finish: FinishTurn,
    timeout_seconds: float,
    agent_version_id: str | None = None,
) -> str:
    """Creates a run and starts executing it in the background.

    Args:
        workspace_id (str): Owning workspace.
        user_id (str | None): User starting the run.
        session_id (str | None): Conversation of the run.
        agent_id (str | None): Executing agent.
        produce (ProduceEvents): Produces the client events of the turn.
        finish (FinishTurn): Saves the turn at the end.
        timeout_seconds (float): Wall-clock limit.
        agent_version_id (str | None, optional): Published agent version; None for a draft.
            Defaults to None.

    Returns:
        str: Run UUID.
    """
    with SessionLocal() as db:
        run = AgentRun(
            workspace_id=workspace_id,
            user_id=user_id,
            session_id=session_id,
            agent_id=agent_id,
            agent_version_id=agent_version_id,
            status=RUNNING,
        )
        db.add(run)
        db.commit()
        run_id = run.id
    channel = _Channel()
    _CHANNELS[run_id] = channel
    task = asyncio.create_task(_execute(run_id, produce, finish, timeout_seconds, channel))
    channel.task = task
    watcher = asyncio.create_task(_watch_cancel(run_id, task))
    for background in (task, watcher):
        # [GC Safety] Keep references: runs outlive the request that started them
        _TASKS.add(background)
        background.add_done_callback(_TASKS.discard)
    task.add_done_callback(lambda _: _schedule_channel_cleanup(run_id))
    return run_id


def _schedule_channel_cleanup(run_id: str) -> None:
    """Drops a finished run's live channel after a grace period; its events stay stored.

    Args:
        run_id (str): Run UUID.
    """
    loop = asyncio.get_event_loop()
    loop.call_later(_CHANNEL_GRACE_SECONDS, lambda: _CHANNELS.pop(run_id, None))


def get_owned_run(run_id: str, workspace_id: str, user_id: str) -> AgentRun | None:
    """Loads a run if it belongs to the caller.

    Args:
        run_id (str): Run UUID.
        workspace_id (str): Caller's workspace.
        user_id (str): Caller.

    Returns:
        AgentRun | None: The run, or None when missing or owned by someone else.
    """
    with SessionLocal() as db:
        run = (
            db.query(AgentRun)
            .filter(
                AgentRun.id == run_id,
                AgentRun.workspace_id == workspace_id,
                AgentRun.user_id == user_id,
            )
            .first()
        )
        if run is not None:
            db.expunge(run)
        return run


def request_cancel(run_id: str) -> None:
    """Stops a run, from this or any other backend instance.

    Args:
        run_id (str): Run UUID (ownership already checked).
    """
    with SessionLocal() as db:
        db.query(AgentRun).filter(AgentRun.id == run_id, AgentRun.status == RUNNING).update(
            {"cancel_requested": True}
        )
        db.commit()
    channel = _CHANNELS.get(run_id)
    if channel is not None and channel.task is not None and not channel.task.done():
        channel.task.cancel()


def active_run_id(session_id: str, workspace_id: str, user_id: str) -> str | None:
    """Finds the run still executing in a conversation.

    Args:
        session_id (str): Conversation UUID.
        workspace_id (str): Caller's workspace.
        user_id (str): Caller.

    Returns:
        str | None: Run UUID, or None when no run is executing.
    """
    with SessionLocal() as db:
        run_id: str | None = (
            db.query(AgentRun.id)
            .filter(
                AgentRun.session_id == session_id,
                AgentRun.workspace_id == workspace_id,
                AgentRun.user_id == user_id,
                AgentRun.status == RUNNING,
            )
            .order_by(AgentRun.created_at.desc())
            .limit(1)
            .scalar()
        )
        return run_id


def _stored_events(run_id: str, after: int) -> tuple[list[tuple[int, dict[str, Any]]], str]:
    """Reads stored events after a position, with the run status.

    Args:
        run_id (str): Run UUID.
        after (int): Last event number already received.

    Returns:
        tuple: Events ``(seq, payload)`` in order, and the run status.
    """
    with SessionLocal() as db:
        rows = (
            db.query(AgentRunEvent.seq, AgentRunEvent.payload)
            .filter(AgentRunEvent.run_id == run_id, AgentRunEvent.seq > after)
            .order_by(AgentRunEvent.seq)
            .all()
        )
        status = db.query(AgentRun.status).filter(AgentRun.id == run_id).scalar() or "failed"
    return [(seq, payload) for seq, payload in rows], status


def _sse(seq: int, payload: dict[str, Any]) -> str:
    """Formats one event for Server-Sent Events, with its number for resuming.

    Args:
        seq (int): Event number.
        payload (dict[str, Any]): Event.

    Returns:
        str: SSE frame.
    """
    return f"data: {json.dumps({**payload, 'seq': seq})}\n\n"


async def stream_run(run_id: str, after: int = 0) -> AsyncIterator[str]:
    """Streams a run's events from a position, live while it executes.

    Closing the stream never stops the run.

    Args:
        run_id (str): Run UUID (ownership already checked).
        after (int): Last event number the client already has.

    Yields:
        str: SSE frames, ending with ``[DONE]`` once the run is over.
    """
    yield f"data: {json.dumps({'run_id': run_id})}\n\n"
    last = after
    channel = _CHANNELS.get(run_id)
    if channel is not None:
        # [Live] Same process: read the in-memory log, wake up on each new event
        while True:
            waiter = channel.changed
            for seq, payload in channel.events:
                if seq > last:
                    last = seq
                    yield _sse(seq, payload)
            if channel.finished and all(seq <= last for seq, _ in channel.events):
                break
            try:
                await asyncio.wait_for(waiter.wait(), timeout=15)
            except TimeoutError:
                # [Proxies] A comment line keeps idle connections open during long tool calls
                yield ": keep-alive\n\n"
    else:
        # [Remote] Another instance runs it (or it is over): follow the stored events
        while True:
            events, status = _stored_events(run_id, last)
            for seq, payload in events:
                last = seq
                yield _sse(seq, payload)
            if status in _FINAL_STATUSES and not events:
                break
            await asyncio.sleep(_REMOTE_POLL_SECONDS)
    yield "data: [DONE]\n\n"
