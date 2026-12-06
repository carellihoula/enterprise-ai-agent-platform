"""Wall-clock limits of runs that pause while a person decides.

A run's time limit protects against agents that loop or hang, not against people taking time
to approve an action. Runs register their ``asyncio.timeout`` here; waiting for a human
approval then pushes back every registered deadline (the run's, and those of the delegating
runs above a sub-agent) by the time spent waiting.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar

_DEADLINES: ContextVar[tuple[asyncio.Timeout, ...]] = ContextVar("run_deadlines", default=())


@asynccontextmanager
async def run_time_limit(seconds: float) -> AsyncIterator[asyncio.Timeout]:
    """Applies a wall-clock limit to the enclosed run, and registers it for approval pauses.

    Args:
        seconds (float): Time limit.

    Yields:
        asyncio.Timeout: The underlying timeout.

    Raises:
        TimeoutError: When the limit is reached.
    """
    async with asyncio.timeout(seconds) as limit:
        token = _DEADLINES.set((*_DEADLINES.get(), limit))
        try:
            yield limit
        finally:
            try:
                _DEADLINES.reset(token)
            except ValueError:
                # [Generator Cleanup] A run inside an async generator may be closed from another
                # context; its registration then ends with that context anyway
                pass


def extend_run_deadlines(seconds: float) -> None:
    """Pushes back the deadlines of the current run and of the runs that delegated to it.

    Args:
        seconds (float): Time to add, typically the time spent waiting for a person.
    """
    if seconds <= 0:
        return
    for limit in _DEADLINES.get():
        when = limit.when()
        if when is not None and not limit.expired():
            limit.reschedule(when + seconds)
