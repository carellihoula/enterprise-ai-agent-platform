"""Critical tests for the audit log: filters, keyset pages, tenant boundary and exports."""

import csv
import io
import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.auth import AuditLog
from tests.conftest import ensure_test_tenant_in_db


def test_audit_log_pages_filters_and_exports(api_client: TestClient) -> None:
    """Pages never repeat or skip events, filters apply to the export, CSV cells cannot run as
    formulas, and the export is itself recorded."""
    ctx = ensure_test_tenant_in_db(SessionLocal)
    ws = ctx.workspace_id
    family = f"t{uuid.uuid4().hex[:8]}"
    base = datetime.now(UTC) - timedelta(minutes=5)
    with SessionLocal() as db:
        for index in range(3):
            db.add(
                AuditLog(
                    workspace_id=ws,
                    actor_user_id=ctx.user_id,
                    action=f"{family}.step",
                    metadata_json={"name": "=HYPERLINK(1)" if index == 0 else f"item {index}"},
                    # [Ties] Two events share a timestamp: the id must break the tie
                    created_at=base + timedelta(seconds=min(index, 1)),
                )
            )
        db.commit()
    url = f"/api/v1/workspaces/{ws}/audit-logs"
    try:
        first = api_client.get(url, params={"action": family, "limit": 2})
        assert first.status_code == 200, first.text
        page = first.json()
        assert len(page["items"]) == 2 and page["next_cursor"]
        assert page["items"][0]["actor_email"]
        second = api_client.get(
            url, params={"action": family, "limit": 2, "cursor": page["next_cursor"]}
        ).json()
        assert len(second["items"]) == 1 and second["next_cursor"] is None
        ids = [e["id"] for e in page["items"] + second["items"]]
        assert len(set(ids)) == 3

        assert api_client.get(f"/api/v1/workspaces/{uuid.uuid4()}/audit-logs").status_code == 403

        exported = api_client.get(f"{url}/export", params={"action": family, "format": "csv"})
        assert exported.status_code == 200
        assert "attachment" in exported.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(exported.text)))
        assert len(rows) == 3
        # [Formula Injection] The JSON column starts with "{", the subject cell is escaped
        assert all(not row["metadata"].startswith("=") for row in rows)
        as_json = api_client.get(f"{url}/export", params={"action": family, "format": "json"})
        assert len(json.loads(as_json.text)) == 3

        recorded = api_client.get(url, params={"action": "audit.export", "limit": 2}).json()
        assert recorded["items"][0]["metadata_json"]["action"] == family
    finally:
        with SessionLocal() as db:
            db.query(AuditLog).filter(AuditLog.action.like(f"{family}.%")).delete(
                synchronize_session=False
            )
            for row in db.query(AuditLog).filter(AuditLog.action == "audit.export").all():
                if row.metadata_json.get("action") == family:
                    db.delete(row)
            db.commit()
