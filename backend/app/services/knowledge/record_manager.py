"""Postgres record manager for LangChain's indexing API, stored in an Alembic-managed table.

LangChain's own SQL record manager creates its table at runtime; this implementation keeps the
same contract on ``knowledge_index_records`` so the schema stays under migrations. One
namespace is used per knowledge base, and the source document id is the group id, which lets
the indexing API skip unchanged chunks and delete the stale chunks of a modified document.
"""

import asyncio
import time
from collections.abc import Sequence

from langchain_core.indexing import RecordManager
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import SessionLocal
from app.models.knowledge import KnowledgeIndexRecord


def knowledge_namespace(knowledge_base_id: str) -> str:
    """Builds the record-manager namespace of a knowledge base.

    Args:
        knowledge_base_id (str): Knowledge base UUID.

    Returns:
        str: Namespace string.
    """
    return f"kb/{knowledge_base_id}"


class PostgresRecordManager(RecordManager):
    """``RecordManager`` backed by the ``knowledge_index_records`` table.

    Attributes:
        namespace (str): Namespace isolating one knowledge base.
    """

    def __init__(
        self, namespace: str, session_factory: sessionmaker[Session] = SessionLocal
    ) -> None:
        """Initializes the record manager.

        Args:
            namespace (str): Namespace isolating one knowledge base.
            session_factory (sessionmaker[Session]): Factory for database sessions.
        """
        super().__init__(namespace)
        self._session_factory = session_factory

    def create_schema(self) -> None:
        """No-op: the table is created by Alembic migrations."""

    async def acreate_schema(self) -> None:
        """No-op: the table is created by Alembic migrations."""

    def get_time(self) -> float:
        """Returns the database server time, so all workers share one clock.

        Returns:
            float: Seconds since the epoch.
        """
        with self._session_factory() as db:
            if db.get_bind().dialect.name == "postgresql":
                value = db.execute(select(func.extract("epoch", func.now()))).scalar_one()
                return float(value)
        return time.time()

    async def aget_time(self) -> float:
        """Async variant of ``get_time``.

        Returns:
            float: Seconds since the epoch.
        """
        return await asyncio.to_thread(self.get_time)

    def update(
        self,
        keys: Sequence[str],
        *,
        group_ids: Sequence[str | None] | None = None,
        time_at_least: float | None = None,
    ) -> None:
        """Upserts chunk keys with their source document and the current time.

        Args:
            keys (Sequence[str]): Chunk keys written to the vector store.
            group_ids (Sequence[str | None] | None): Source document id for each key.
            time_at_least (float | None): Lower bound for the server time, guarding clock drift.

        Raises:
            ValueError: If ``group_ids`` does not match ``keys`` or the clock went backwards.
        """
        if not keys:
            return
        if group_ids is None:
            group_ids = [None] * len(keys)
        if len(group_ids) != len(keys):
            raise ValueError("Number of keys does not match number of group_ids.")
        now = self.get_time()
        if time_at_least and now < time_at_least:
            raise ValueError(f"Time sync issue: {now} < {time_at_least}")
        rows = [
            {"namespace": self.namespace, "key": key, "group_id": group_id, "updated_at": now}
            for key, group_id in zip(keys, group_ids, strict=True)
        ]
        with self._session_factory() as db:
            dialect = db.get_bind().dialect.name
            insert_fn = pg_insert if dialect == "postgresql" else sqlite_insert
            stmt = insert_fn(KnowledgeIndexRecord).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["namespace", "key"],
                set_={"group_id": stmt.excluded.group_id, "updated_at": stmt.excluded.updated_at},
            )
            db.execute(stmt)
            db.commit()

    async def aupdate(
        self,
        keys: Sequence[str],
        *,
        group_ids: Sequence[str | None] | None = None,
        time_at_least: float | None = None,
    ) -> None:
        """Async variant of ``update``.

        Args:
            keys (Sequence[str]): Chunk keys written to the vector store.
            group_ids (Sequence[str | None] | None): Source document id for each key.
            time_at_least (float | None): Lower bound for the server time.
        """
        await asyncio.to_thread(self.update, keys, group_ids=group_ids, time_at_least=time_at_least)

    def exists(self, keys: Sequence[str]) -> list[bool]:
        """Reports which keys are already recorded.

        Args:
            keys (Sequence[str]): Chunk keys to look up.

        Returns:
            list[bool]: Presence flag for each key, in order.
        """
        if not keys:
            return []
        with self._session_factory() as db:
            found = set(
                db.execute(
                    select(KnowledgeIndexRecord.key).where(
                        KnowledgeIndexRecord.namespace == self.namespace,
                        KnowledgeIndexRecord.key.in_(list(keys)),
                    )
                ).scalars()
            )
        return [key in found for key in keys]

    async def aexists(self, keys: Sequence[str]) -> list[bool]:
        """Async variant of ``exists``.

        Args:
            keys (Sequence[str]): Chunk keys to look up.

        Returns:
            list[bool]: Presence flag for each key, in order.
        """
        return await asyncio.to_thread(self.exists, keys)

    def list_keys(
        self,
        *,
        before: float | None = None,
        after: float | None = None,
        group_ids: Sequence[str] | None = None,
        limit: int | None = None,
    ) -> list[str]:
        """Lists recorded keys matching time and group filters.

        Args:
            before (float | None): Only keys updated strictly before this time.
            after (float | None): Only keys updated strictly after this time.
            group_ids (Sequence[str] | None): Only keys of these source documents.
            limit (int | None): Maximum number of keys.

        Returns:
            list[str]: Matching keys.
        """
        stmt = select(KnowledgeIndexRecord.key).where(
            KnowledgeIndexRecord.namespace == self.namespace
        )
        if before is not None:
            stmt = stmt.where(KnowledgeIndexRecord.updated_at < before)
        if after is not None:
            stmt = stmt.where(KnowledgeIndexRecord.updated_at > after)
        if group_ids is not None:
            stmt = stmt.where(KnowledgeIndexRecord.group_id.in_(list(group_ids)))
        if limit:
            stmt = stmt.limit(limit)
        with self._session_factory() as db:
            return list(db.execute(stmt).scalars())

    async def alist_keys(
        self,
        *,
        before: float | None = None,
        after: float | None = None,
        group_ids: Sequence[str] | None = None,
        limit: int | None = None,
    ) -> list[str]:
        """Async variant of ``list_keys``.

        Args:
            before (float | None): Only keys updated strictly before this time.
            after (float | None): Only keys updated strictly after this time.
            group_ids (Sequence[str] | None): Only keys of these source documents.
            limit (int | None): Maximum number of keys.

        Returns:
            list[str]: Matching keys.
        """
        return await asyncio.to_thread(
            self.list_keys, before=before, after=after, group_ids=group_ids, limit=limit
        )

    def delete_keys(self, keys: Sequence[str]) -> None:
        """Deletes recorded keys.

        Args:
            keys (Sequence[str]): Keys to delete.
        """
        if not keys:
            return
        with self._session_factory() as db:
            db.execute(
                delete(KnowledgeIndexRecord).where(
                    KnowledgeIndexRecord.namespace == self.namespace,
                    KnowledgeIndexRecord.key.in_(list(keys)),
                )
            )
            db.commit()

    async def adelete_keys(self, keys: Sequence[str]) -> None:
        """Async variant of ``delete_keys``.

        Args:
            keys (Sequence[str]): Keys to delete.
        """
        await asyncio.to_thread(self.delete_keys, keys)
