"""Agent skills: SKILL.md parsing, on-demand loading tools, and the API with tenant isolation."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal, init_db
from app.models.auth import User, Workspace
from app.models.entities import Agent
from app.models.skills import Skill
from app.services.skills import (
    LoadedSkill,
    SkillParseError,
    build_skill_tools,
    parse_skill_markdown,
    with_skills_catalog,
)

SKILL_MD = """---
name: meeting-minutes
description: Write meeting minutes from raw notes, with decisions and action items.
---
# Meeting minutes

1. List the attendees.
2. Summarize each decision.
"""


def setup_module() -> None:
    """Initializes the database schema before the API tests."""
    init_db()


def test_parse_skill_markdown_reads_frontmatter_and_body() -> None:
    """Name and description come from the frontmatter and the body becomes the instructions."""
    parsed = parse_skill_markdown(SKILL_MD)
    assert parsed.name == "meeting-minutes"
    assert parsed.description.startswith("Write meeting minutes")
    assert parsed.instructions.startswith("# Meeting minutes")


@pytest.mark.parametrize(
    "frontmatter",
    [
        "description: >\n  Review contracts and list\n  risky clauses.",
        "description: |\n  Review contracts and list\n  risky clauses.",
        "description: Review contracts and list\n  risky clauses.",
        'description: "Review contracts and list\n  risky clauses."',
    ],
)
def test_multi_line_descriptions_are_read_as_one_line(frontmatter: str) -> None:
    """Every YAML multi-line form gives the same single line for the agent's skill list."""
    parsed = parse_skill_markdown(f"---\nname: contract-review\n{frontmatter}\n---\nSteps.")
    assert parsed.description == "Review contracts and list risky clauses."


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("# Title\n\nDo things.", "must start with a frontmatter"),
        ("---\ndescription: d\n---\nDo things.", "'name' field"),
        ("---\nname: x\n---\nDo things.", "'description' field"),
        ("---\nname: Meeting Minutes\ndescription: d\n---\nDo things.", "Invalid name"),
        ("---\nname: my--skill\ndescription: d\n---\nDo things.", "Invalid name"),
        (f"---\nname: x\ndescription: {'a' * 1025}\n---\nDo things.", "limit is 1024"),
        ("---\nname: x\ndescription: d\n---\n", "no instructions"),
        ("---\nname: [x\n---\nDo things.", "not valid YAML"),
    ],
)
def test_parse_skill_markdown_is_strict(content: str, message: str) -> None:
    """Nothing is guessed or corrected: an incomplete or invalid file is refused."""
    with pytest.raises(SkillParseError, match=message):
        parse_skill_markdown(content)


def test_skill_tools_load_instructions_and_files_of_attached_skills_only() -> None:
    """load_skill returns the instructions and file list; unknown names return an error."""
    skill = LoadedSkill(
        name="contract-review",
        description="Review contracts",
        instructions="Check the termination clause.",
        resources={"checklist.md": "- Liability cap"},
    )
    tools = {tool.name: tool for tool in build_skill_tools([skill])}

    loaded = tools["load_skill"].invoke({"name": "contract-review"})
    assert "Check the termination clause." in loaded and "checklist.md" in loaded
    assert "Unknown skill" in tools["load_skill"].invoke({"name": "other"})
    assert (
        tools["read_skill_resource"].invoke(
            {"skill": "contract-review", "filename": "checklist.md"}
        )
        == "- Liability cap"
    )
    assert "contract-review: Review contracts" in (with_skills_catalog("Base", [skill]) or "")
    assert build_skill_tools([]) == []


def test_skills_api_and_agent_links_stay_in_the_workspace(api_client: TestClient) -> None:
    """Skills are created and imported; a skill of another workspace is never attached."""
    suffix = uuid.uuid4().hex[:8]
    db = SessionLocal()
    outsider = User(email=f"skills-outsider-{suffix}@example.com", auth_provider="local")
    db.add(outsider)
    db.flush()
    other_ws = Workspace(name="Other", slug=f"skills-other-{suffix}", owner_id=outsider.id)
    db.add(other_ws)
    db.flush()
    foreign = Skill(workspace_id=other_ws.id, name="secret", description="x", instructions="leak")
    db.add(foreign)
    db.commit()
    foreign_id, other_ws_id, outsider_id = foreign.id, other_ws.id, outsider.id
    db.close()
    created_ids: list[str] = []
    agent_id = None
    try:
        created = api_client.post(
            "/api/v1/skills",
            json={
                "name": f"faq-{suffix}",
                "description": "Answer FAQ",
                "instructions": "Be short.",
                "resources": [{"filename": "faq.md", "content": "Q/A"}],
            },
        )
        assert created.status_code == 201, created.text
        skill = created.json()
        created_ids.append(skill["id"])
        assert skill["resources"][0]["filename"] == "faq.md" and skill["can_edit"] is True

        renamed = api_client.put(
            f"/api/v1/skills/{skill['id']}",
            json={"description": "Answer the FAQ\n\n  in two   sentences."},
        )
        assert renamed.json()["description"] == "Answer the FAQ in two sentences."

        duplicate = api_client.post(
            "/api/v1/skills",
            json={"name": f"faq-{suffix}", "description": "d", "instructions": "i"},
        )
        assert duplicate.status_code == 409

        imported = api_client.post(
            "/api/v1/skills/import",
            files={
                "file": ("SKILL.md", SKILL_MD.replace("meeting-minutes", f"minutes-{suffix}", 1))
            },
        )
        assert imported.status_code == 201, imported.text
        created_ids.append(imported.json()["id"])
        split = api_client.post("/api/v1/skills/parse", json={"content": SKILL_MD})
        assert split.status_code == 200
        assert split.json()["name"] == "meeting-minutes"
        assert split.json()["instructions"].startswith("# Meeting minutes")
        bad_split = api_client.post(
            "/api/v1/skills/parse", json={"content": "---\nname: x\n---\nI"}
        )
        assert bad_split.status_code == 422 and "description" in bad_split.text

        refused = api_client.post(
            "/api/v1/skills/import", files={"file": ("notes.md", "# Notes\n\nNo frontmatter.")}
        )
        assert refused.status_code == 422 and "frontmatter" in refused.text

        agent = api_client.post(
            "/api/v1/agents",
            json={
                "name": f"Skilled {suffix}",
                "instructions": "x",
                "model": {"provider_id": "groq", "model_name": "m"},
                "skill_ids": [skill["id"], foreign_id],
            },
        )
        assert agent.status_code == 201, agent.text
        agent_id = agent.json()["id"]
        # [Tenant Isolation] The forged id of another workspace's skill is dropped
        assert agent.json()["skill_ids"] == [skill["id"]]

        listed = {s["id"]: s for s in api_client.get("/api/v1/skills").json()}
        assert listed[skill["id"]]["agent_count"] == 1
        assert foreign_id not in listed

        assert api_client.delete(f"/api/v1/skills/{skill['id']}").status_code == 204
        created_ids.remove(skill["id"])
        assert api_client.get(f"/api/v1/agents/{agent_id}").json()["skill_ids"] == []
    finally:
        db = SessionLocal()
        if agent_id:
            db.query(Agent).filter(Agent.id == agent_id).delete()
        db.query(Skill).filter(Skill.id.in_([*created_ids, foreign_id])).delete()
        db.query(Workspace).filter(Workspace.id == other_ws_id).delete()
        db.query(User).filter(User.id == outsider_id).delete()
        db.commit()
        db.close()
