"""Critical test: a company administrator offboards someone from their workspace only."""

import uuid

from fastapi.testclient import TestClient

from app.core.auth import create_access_token, generate_api_key
from app.core.cache import auth_cache
from app.core.database import SessionLocal
from app.main import app
from app.models.auth import ApiKey, AuditLog, User, Workspace, WorkspaceMember
from app.models.entities import Agent


def test_removing_a_member_cuts_their_access_to_the_company_only() -> None:
    """Keys and work in the company workspace go; the person's own workspace keeps working."""
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        boss = User(email=f"boss-{suffix}@example.com", auth_provider="local", email_verified=True)
        worker = User(
            email=f"worker-{suffix}@example.com", auth_provider="local", email_verified=True
        )
        db.add_all([boss, worker])
        db.flush()
        company = Workspace(
            name=f"Acme {suffix}", slug=f"acme-{suffix}", plan_tier="team", owner_id=boss.id
        )
        own = Workspace(
            name=f"Solo {suffix}", slug=f"solo-{suffix}", plan_tier="personal", owner_id=worker.id
        )
        db.add_all([company, own])
        db.flush()
        db.add_all(
            [
                WorkspaceMember(workspace_id=company.id, user_id=boss.id, role="owner"),
                WorkspaceMember(workspace_id=company.id, user_id=worker.id, role="member"),
                WorkspaceMember(workspace_id=own.id, user_id=worker.id, role="owner"),
            ]
        )
        raw_key, prefix, key_hash = generate_api_key()
        db.add(
            ApiKey(
                workspace_id=company.id,
                user_id=worker.id,
                name="worker key",
                key_prefix=prefix,
                key_hash=key_hash,
                scopes=[],
            )
        )
        agent = Agent(
            workspace_id=company.id,
            created_by=worker.id,
            name=f"Worker agent {suffix}",
            instructions="x",
            provider_id="openai",
            model_name="gpt-test",
        )
        db.add(agent)
        db.commit()
        ids = {"boss": boss.id, "worker": worker.id, "company": company.id, "own": own.id}
        agent_id = agent.id
        boss_token = create_access_token(boss.id, boss.token_version, workspace_id=company.id)
        worker_own = create_access_token(worker.id, worker.token_version, workspace_id=own.id)

    client = TestClient(app)
    as_key = {"Authorization": f"Bearer {raw_key}", "X-Workspace-Id": ids["company"]}
    as_boss = {"Authorization": f"Bearer {boss_token}", "X-Workspace-Id": ids["company"]}
    as_worker_home = {"Authorization": f"Bearer {worker_own}", "X-Workspace-Id": ids["own"]}
    try:
        auth_cache.reset_memory_store()
        assert client.get("/api/v1/agents", headers=as_key).status_code == 200

        removed = client.delete(
            f"/api/v1/workspaces/{ids['company']}/members/{ids['worker']}", headers=as_boss
        )
        assert removed.status_code == 204, removed.text

        # [No Grace Period] The cached key must stop working at once
        assert client.get("/api/v1/agents", headers=as_key).status_code in (401, 403)
        assert client.get("/api/v1/agents", headers=as_worker_home).status_code == 200
        with SessionLocal() as db:
            handed = db.get(Agent, agent_id)
            assert handed is not None and handed.created_by == ids["boss"]
            worker_account = db.get(User, ids["worker"])
            assert worker_account is not None and worker_account.is_active
            logged = db.query(AuditLog).filter_by(action="member.remove", resource_id=ids["worker"])
            assert logged.one().metadata_json["items_transferred"] == 1
    finally:
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.id == agent_id).delete()
            db.query(ApiKey).filter(ApiKey.user_id == ids["worker"]).delete()
            db.query(AuditLog).filter(
                AuditLog.workspace_id.in_([ids["company"], ids["own"]])
            ).delete()
            db.query(WorkspaceMember).filter(
                WorkspaceMember.workspace_id.in_([ids["company"], ids["own"]])
            ).delete()
            db.query(Workspace).filter(Workspace.id.in_([ids["company"], ids["own"]])).delete()
            db.query(User).filter(User.id.in_([ids["boss"], ids["worker"]])).delete()
            db.commit()
