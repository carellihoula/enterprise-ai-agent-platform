"""Spreadsheet ingestion into SQL tables and the guards of the ``query_tables`` tool.

Runs the real ingestion of CSV files for two workspaces, then checks that queries compute exact
results, cannot modify data and cannot reach another workspace's tables.
"""

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from sqlalchemy import text

from app.core.database import SessionLocal, engine
from app.models.auth import User, Workspace
from app.models.knowledge import KnowledgeBase, KnowledgeDocument, KnowledgeTable
from app.services.knowledge import ingestion
from app.services.knowledge.embeddings import EmbeddingTarget, KnowledgeEmbeddings
from app.services.knowledge.table_store import (
    TableQueryError,
    run_readonly_query,
    workspace_reader_role,
    workspace_schema,
)
from app.services.knowledge.table_tool import build_table_query_tool
from app.services.storage_service import get_storage_backend
from tests.integration.test_knowledge_pgvector import _postgres_with_pgvector, make_knowledge_base

pytestmark = pytest.mark.integration

SALES_CSV = (
    "Mois;Région;Ventes;Prix unitaire\n"
    "2026-01;Nord;120;10,50\n"
    "2026-02;Nord;95;10,50\n"
    "2026-03;Sud;140;11,00\n"
    "2026-03;Nord;60;10,50\n"
).encode("cp1252")


@pytest.fixture
def two_workspaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[dict[str, Any], None, None]:
    """Ingests the same CSV in two workspaces and yields their ids and tables.

    Args:
        tmp_path (Path): Local storage directory.
        monkeypatch (pytest.MonkeyPatch): Patching helper.

    Yields:
        dict[str, Any]: Per-tenant workspace id, knowledge base id and table registry rows.
    """
    if not _postgres_with_pgvector():
        pytest.skip("Postgres with pgvector is not available")
    monkeypatch.setenv("CHAT_UPLOADS_DIR", str(tmp_path))
    target = EmbeddingTarget(provider="ollama", model="fake", dimension=768)
    fake = KnowledgeEmbeddings(DeterministicFakeEmbedding(size=768), target, 16)
    monkeypatch.setattr(ingestion, "resolve_embedding_target", lambda db, kb: target)
    monkeypatch.setattr(ingestion, "build_embeddings", lambda resolved: fake)

    suffix = uuid.uuid4().hex[:10]
    db = SessionLocal()
    user = User(email=f"tables-{suffix}@example.com", auth_provider="local")
    db.add(user)
    db.flush()
    ids: dict[str, Any] = {"user_id": user.id}
    for tenant in ("a", "b"):
        workspace = Workspace(
            name=f"Tables {tenant}", slug=f"tables-{tenant}-{suffix}", owner_id=user.id
        )
        db.add(workspace)
        db.flush()
        kb = make_knowledge_base(db, workspace.id, "Sheets")
        document = KnowledgeDocument(
            workspace_id=workspace.id,
            knowledge_base_id=kb.id,
            filename="ventes.csv",
            file_type="csv",
            mime_type="text/csv",
            size_bytes=len(SALES_CSV),
            content_sha256=uuid.uuid4().hex,
            storage_key=f"knowledge/{workspace.id}/ventes.csv",
        )
        db.add(document)
        db.flush()
        get_storage_backend().put_bytes(document.storage_key, SALES_CSV, "text/csv")
        ids[tenant] = {"workspace_id": workspace.id, "kb_id": kb.id, "document_id": document.id}
    db.commit()
    db.close()
    yield ids

    db = SessionLocal()
    for tenant in ("a", "b"):
        stored_kb = db.get(KnowledgeBase, ids[tenant]["kb_id"])
        if stored_kb is not None:
            ingestion.clear_knowledge_base_index(db, stored_kb)
            db.commit()
        db.query(Workspace).filter_by(id=ids[tenant]["workspace_id"]).delete()
        db.commit()
        schema = workspace_schema(ids[tenant]["workspace_id"])
        role = workspace_reader_role(ids[tenant]["workspace_id"])
        db.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        db.execute(text(f'DROP ROLE IF EXISTS "{role}"'))
        db.commit()
    db.query(User).filter_by(id=ids["user_id"]).delete()
    db.commit()
    db.close()


async def _ingest(ids: dict[str, Any]) -> dict[str, KnowledgeTable]:
    """Ingests both documents and returns each tenant's table registry row.

    Args:
        ids (dict[str, Any]): Fixture ids.

    Returns:
        dict[str, KnowledgeTable]: Table by tenant.
    """
    for tenant in ("a", "b"):
        await ingestion.ingest_document(ids[tenant]["document_id"])
    with SessionLocal() as db:
        return {
            tenant: db.query(KnowledgeTable).filter_by(document_id=ids[tenant]["document_id"]).one()
            for tenant in ("a", "b")
        }


@pytest.mark.asyncio
async def test_query_computes_exact_totals(two_workspaces: dict[str, Any]) -> None:
    """A SQL aggregate returns the exact total from the CSV values."""
    tables = await _ingest(two_workspaces)
    table = tables["a"]
    assert [column["name"] for column in table.columns] == [
        "mois",
        "region",
        "ventes",
        "prix_unitaire",
    ]
    allowed = {(table.schema_name, table.table_name)}
    result = run_readonly_query(
        two_workspaces["a"]["workspace_id"],
        allowed,
        f"SELECT region, SUM(ventes * prix_unitaire) AS chiffre FROM {table.table_name} "
        "WHERE region LIKE 'N%' GROUP BY region;",
    )
    assert result.columns == ["region", "chiffre"]
    assert result.rows[0][0] == "Nord" and float(result.rows[0][1]) == pytest.approx(2887.5)

    with SessionLocal() as db:
        document = db.get(KnowledgeDocument, two_workspaces["a"]["document_id"])
        assert document is not None and document.status == "ready"
        tool = build_table_query_tool(
            db, two_workspaces["a"]["workspace_id"], [two_workspaces["a"]["kb_id"]]
        )
    assert tool is not None and table.table_name in tool.description
    output = await tool.ainvoke({"sql": f"SELECT COUNT(*) AS n FROM {table.table_name}"})
    assert "| n |" in output and "| 4 |" in output


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM {table}",
        "UPDATE {table} SET ventes = 0",
        "WITH gone AS (DELETE FROM {table} RETURNING *) SELECT * FROM gone",
        "SELECT 1; DROP TABLE {table}",
        "DROP TABLE {table}",
    ],
)
async def test_writes_are_refused_and_data_is_untouched(
    two_workspaces: dict[str, Any], statement: str
) -> None:
    """Every modifying query is refused and the table keeps all its rows."""
    table = (await _ingest(two_workspaces))["a"]
    allowed = {(table.schema_name, table.table_name)}
    with pytest.raises(TableQueryError):
        run_readonly_query(
            two_workspaces["a"]["workspace_id"], allowed, statement.format(table=table.table_name)
        )
    with engine.connect() as connection:
        count = connection.execute(
            text(f'SELECT COUNT(*) FROM "{table.schema_name}"."{table.table_name}"')
        ).scalar()
    assert count == 4


@pytest.mark.asyncio
async def test_other_workspace_tables_and_app_tables_are_unreachable(
    two_workspaces: dict[str, Any],
) -> None:
    """Workspace A cannot read workspace B's table, nor the platform's own tables."""
    tables = await _ingest(two_workspaces)
    own, other = tables["a"], tables["b"]
    allowed = {(own.schema_name, own.table_name)}
    workspace_id = two_workspaces["a"]["workspace_id"]
    for statement in (
        f'SELECT * FROM "{other.schema_name}"."{other.table_name}"',
        "SELECT email FROM public.users",
        "SELECT * FROM knowledge_documents",
    ):
        with pytest.raises(TableQueryError):
            run_readonly_query(workspace_id, allowed, statement)
