"""API endpoints for managing Model Context Protocol (MCP) server configurations.

This module provides FastAPI routes for listing, synchronizing, creating, updating,
and deleting MCP server configurations in both structured form and raw mcp.json formats.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.engine.mcp_client import probe_mcp_server
from app.models.entities import Agent, McpServer
from app.models.mcp import (
    McpCatalogEnvVar,
    McpCatalogResponse,
    McpCatalogServer,
    McpConfigResponse,
    McpConfigSyncRequest,
    McpConnectionStatus,
    McpServerPayload,
    McpServerResponse,
    McpTestResponse,
    McpToolInfo,
    McpTransport,
    parse_mcp_json_entry,
    server_to_mcp_json_entry,
)
from app.services.mcp_catalog import (
    CATALOG,
    StdioPolicyError,
    apply_stdio_policy,
    current_stdio_mode,
)
from app.services.mcp_secrets import (
    decrypt_secret_map,
    encrypt_secret_map,
    mask_secret_map,
    merge_secret_map,
)

router = APIRouter(prefix="/mcp", tags=["MCP"])


def _to_server_response(record: McpServer) -> McpServerResponse:
    """Converts a McpServer ORM entity into a McpServerResponse schema.

    Args:
        record (McpServer): Database ORM entity.

    Returns:
        McpServerResponse: Validated public response schema.
    """
    transport_val: McpTransport = (
        record.transport if record.transport in ("stdio", "http", "sse") else "stdio"  # type: ignore[assignment]
    )
    conn_status: McpConnectionStatus = (
        record.connection_status
        if record.connection_status in ("idle", "connected", "failed")
        else "idle"  # type: ignore[assignment]
    )
    parsed_tools = [
        McpToolInfo(**t) if isinstance(t, dict) else McpToolInfo(name=str(t))
        for t in (record.discovered_tools or [])
    ]
    return McpServerResponse(
        id=record.id,
        agent_id=record.agent_id,
        name=record.name,
        type=transport_val,
        command=record.command or "",
        args=record.args or [],
        # [Secrets] Values are never returned in clear; a masked value sent back keeps the secret
        env=mask_secret_map(record.env),
        url=record.url or "",
        headers=mask_secret_map(record.headers),
        disabled=bool(record.disabled),
        extra=record.extra or {},
        connection_status=conn_status,
        connection_message=record.connection_message,
        tools_count=record.tools_count or 0,
        discovered_tools=parsed_tools,
        latency_ms=record.latency_ms,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _build_config_response(records: list[McpServer]) -> McpConfigResponse:
    """Builds a synchronized McpConfigResponse containing structured servers and mcpServers JSON map.

    Args:
        records (list[McpServer]): Ordered list of ORM server entities.

    Returns:
        McpConfigResponse: Combined structured and mcp.json representation.
    """
    server_responses = [_to_server_response(r) for r in records]
    mcp_map: dict[str, dict[str, Any]] = {}
    for srv in server_responses:
        mcp_map[srv.name] = server_to_mcp_json_entry(srv)

    return McpConfigResponse(servers=server_responses, mcpServers=mcp_map)


def _query_scoped_servers(
    db: Session,
    agent_id: str | None,
    workspace_id: str | None = None,
) -> list[McpServer]:
    """Queries MCP server records filtered by workspace and optional agent_id scope."""
    query = db.query(McpServer)
    if workspace_id is not None:
        query = query.filter(McpServer.workspace_id == workspace_id)
    if agent_id:
        return (
            query.filter(McpServer.agent_id == agent_id)
            .order_by(McpServer.sort_order.asc(), McpServer.created_at.asc())
            .all()
        )
    # [Global Catalog] Return all workspace servers (including legacy agent-scoped rows)
    return query.order_by(
        McpServer.agent_id.is_(None).desc(),
        McpServer.sort_order.asc(),
        McpServer.created_at.asc(),
    ).all()


def _apply_stdio_policy(item: McpServerPayload, ctx: AuthContext) -> McpServerPayload:
    """Applies the platform's stdio policy to a server sent by the caller.

    Remote Streamable HTTP and SSE servers are untouched. Local (stdio) servers must come from
    the approved catalog, which replaces whatever command the request contained; free commands
    are only accepted in ``unrestricted`` mode, from workspace admins.

    Args:
        item (McpServerPayload): Server configuration sent by the caller.
        ctx (AuthContext): Caller context (its role matters in ``unrestricted`` mode).

    Returns:
        McpServerPayload: The configuration to save or test.

    Raises:
        HTTPException: 422 or 403 with the reason when the server is not allowed.
    """
    try:
        return apply_stdio_policy(item, ctx.role)
    except StdioPolicyError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def _ensure_agent_in_workspace(db: Session, agent_id: str | None, workspace_id: str) -> None:
    """Rejects an ``agent_id`` scope that does not belong to the caller's workspace.

    Args:
        db (Session): Active database session.
        agent_id (str | None): Optional agent UUID from the query string.
        workspace_id (str): Caller workspace UUID.

    Raises:
        HTTPException: 404 when the agent is not in the workspace.
    """
    if agent_id is None:
        return
    found = (
        db.query(Agent.id).filter(Agent.id == agent_id, Agent.workspace_id == workspace_id).first()
    )
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_id}' not found."
        )


def _stored_secrets(
    item: McpServerPayload, target: McpServer | None
) -> tuple[dict[str, str], dict[str, str]]:
    """Resolves the plaintext environment and headers a server should keep after an edit.

    Args:
        item (McpServerPayload): Incoming configuration (possibly with masked values).
        target (McpServer | None): Existing record, or None for a new server.

    Returns:
        tuple[dict[str, str], dict[str, str]]: Plaintext env (stdio only) and headers (remote
        only).
    """
    env = merge_secret_map(item.env, target.env if target else None) if item.type == "stdio" else {}
    headers = (
        merge_secret_map(item.headers, target.headers if target else None)
        if item.type != "stdio"
        else {}
    )
    return env, headers


def _sync_agent_mcp_tools(db: Session, agent_id: str, records: list[McpServer]) -> None:
    """Synchronizes an Agent's tools JSON column with its bound MCP server configurations.

    Args:
        db (Session): Active database session.
        agent_id (str): Target Agent UUID.
        records (list[McpServer]): Current MCP server records for the agent.
    """
    workspace_ids = {r.workspace_id for r in records}
    query = db.query(Agent).filter(Agent.id == agent_id)
    if len(workspace_ids) == 1:
        query = query.filter(Agent.workspace_id == next(iter(workspace_ids)))
    agent = query.first()
    if not agent:
        return

    # [Tool Preservation] Keep non-MCP tools intact while refreshing MCP server tool bindings
    existing_non_mcp = [
        t for t in (agent.tools or []) if isinstance(t, dict) and t.get("type") != "mcp"
    ]
    mcp_tool_entries = [
        {
            "name": r.name,
            "type": "mcp",
            "description": f"MCP ({r.transport}) server: {r.name}",
            # [Secrets] Agent tools are returned by the agents API: keep credentials out of them
            "config": {
                key: value
                for key, value in server_to_mcp_json_entry(_to_server_response(r)).items()
                if key not in ("env", "headers")
            },
        }
        for r in records
        if not r.disabled
    ]
    agent.tools = existing_non_mcp + mcp_tool_entries


@router.get("", response_model=McpConfigResponse, status_code=status.HTTP_200_OK)
def get_mcp_config(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_READ.value))],
    db: Annotated[Session, Depends(get_db)],
    agent_id: Annotated[str | None, Query(description="Optional agent ID scope")] = None,
) -> McpConfigResponse:
    """Retrieves the workspace MCP server configuration in structured and mcp.json formats."""
    _ensure_agent_in_workspace(db, agent_id, ctx.workspace_id)
    records = _query_scoped_servers(db, agent_id, workspace_id=ctx.workspace_id)
    return _build_config_response(records)


@router.put("", response_model=McpConfigResponse, status_code=status.HTTP_200_OK)
def sync_mcp_config(
    payload: McpConfigSyncRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
    agent_id: Annotated[str | None, Query(description="Optional agent ID scope")] = None,
) -> McpConfigResponse:
    """Atomically synchronizes the full MCP server configuration from form items or mcp.json.

    Args:
        payload (McpConfigSyncRequest): Sync payload containing either 'servers' or 'mcpServers'.
        db (Session): Database session dependency.
        agent_id (str | None): Optional agent UUID to scope configuration.

    Returns:
        McpConfigResponse: Updated and persisted MCP configuration.

    Raises:
        HTTPException: If validation fails or duplicate server names are detected.
    """
    normalized_items: list[McpServerPayload] = []

    if payload.servers is not None:
        normalized_items = payload.servers
    elif payload.mcpServers is not None:
        try:
            normalized_items = [
                parse_mcp_json_entry(name, cfg) for name, cfg in payload.mcpServers.items()
            ]
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'servers' list or 'mcpServers' object must be provided.",
        )

    normalized_items = [_apply_stdio_policy(item, ctx) for item in normalized_items]

    # [Uniqueness Check] Reject duplicate server identifiers within the same configuration scope
    seen_names: set[str] = set()
    for item in normalized_items:
        if item.name in seen_names:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate MCP server name '{item.name}'.",
            )
        seen_names.add(item.name)

    _ensure_agent_in_workspace(db, agent_id, ctx.workspace_id)
    existing_records = _query_scoped_servers(db, agent_id, workspace_id=ctx.workspace_id)
    existing_by_id = {r.id: r for r in existing_records}
    existing_by_name = {r.name: r for r in existing_records}

    kept_ids: set[str] = set()
    updated_records: list[McpServer] = []
    added: list[str] = []
    changed: list[str] = []

    for index, item in enumerate(normalized_items):
        # [Identity Resolution] Match by explicit ID first, falling back to server name
        target = (
            existing_by_id.get(item.id)
            if item.id and item.id in existing_by_id
            else existing_by_name.get(item.name)
        )
        if target and target.id not in kept_ids:
            plain_env, plain_headers = _stored_secrets(item, target)
            config_changed = (
                target.name != item.name
                or target.transport != item.type
                or (target.command or "") != (item.command if item.type == "stdio" else "")
                or (target.args or []) != (item.args if item.type == "stdio" else [])
                or decrypt_secret_map(target.env) != plain_env
                or (target.url or "") != (item.url if item.type != "stdio" else "")
                or decrypt_secret_map(target.headers) != plain_headers
            )
            if config_changed or target.disabled != item.disabled:
                changed.append(item.name)
            target.name = item.name
            target.transport = item.type
            target.command = item.command if item.type == "stdio" else ""
            target.args = item.args if item.type == "stdio" else []
            target.env = encrypt_secret_map(plain_env)
            target.url = item.url if item.type != "stdio" else ""
            target.headers = encrypt_secret_map(plain_headers)
            target.disabled = item.disabled
            target.extra = item.extra
            target.sort_order = index

            # [Status Persistence] Keep tested status unless config changed without a fresh test
            if item.connection_status != "idle":
                target.connection_status = item.connection_status
                target.connection_message = item.connection_message
                target.tools_count = item.tools_count
                target.discovered_tools = [t.model_dump() for t in item.discovered_tools]
                target.latency_ms = item.latency_ms
            elif config_changed:
                target.connection_status = "idle"
                target.connection_message = None
                target.tools_count = 0
                target.discovered_tools = []
                target.latency_ms = None

            kept_ids.add(target.id)
            updated_records.append(target)
        else:
            plain_env, plain_headers = _stored_secrets(item, None)
            new_record = McpServer(
                workspace_id=ctx.workspace_id,
                created_by=ctx.user_id,
                agent_id=agent_id,
                name=item.name,
                transport=item.type,
                command=item.command if item.type == "stdio" else "",
                args=item.args if item.type == "stdio" else [],
                env=encrypt_secret_map(plain_env),
                url=item.url if item.type != "stdio" else "",
                headers=encrypt_secret_map(plain_headers),
                disabled=item.disabled,
                extra=item.extra,
                sort_order=index,
                connection_status=item.connection_status,
                connection_message=item.connection_message,
                tools_count=item.tools_count,
                discovered_tools=[t.model_dump() for t in item.discovered_tools],
                latency_ms=item.latency_ms,
            )
            db.add(new_record)
            updated_records.append(new_record)
            added.append(item.name)

    # [Cleanup] Remove servers omitted from the synchronized configuration
    removed: list[str] = []
    for old_record in existing_records:
        if old_record.id not in kept_ids:
            removed.append(old_record.name)
            db.delete(old_record)

    db.flush()

    if agent_id:
        _sync_agent_mcp_tools(db, agent_id, updated_records)
    # [Audit] The form saves often: record only real changes, and never secret values
    if added or changed or removed:
        record_audit_event(
            db,
            "mcp.config_update",
            workspace_id=ctx.workspace_id,
            actor_user_id=ctx.user_id,
            resource_type="agent" if agent_id else "workspace",
            resource_id=agent_id or ctx.workspace_id,
            metadata={"added": added, "changed": changed, "removed": removed},
        )

    db.commit()
    for rec in updated_records:
        db.refresh(rec)

    return _build_config_response(updated_records)


@router.post("/servers", response_model=McpServerResponse, status_code=status.HTTP_201_CREATED)
def create_mcp_server(
    payload: McpServerPayload,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
    agent_id: Annotated[str | None, Query(description="Optional agent ID scope")] = None,
) -> McpServerResponse:
    """Creates a single MCP server configuration entry in the active workspace."""
    payload = _apply_stdio_policy(payload, ctx)
    _ensure_agent_in_workspace(db, agent_id, ctx.workspace_id)
    existing = _query_scoped_servers(db, agent_id, workspace_id=ctx.workspace_id)
    if any(r.name == payload.name for r in existing):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MCP server '{payload.name}' already exists.",
        )

    record = McpServer(
        workspace_id=ctx.workspace_id,
        created_by=ctx.user_id,
        agent_id=agent_id,
        name=payload.name,
        transport=payload.type,
        command=payload.command if payload.type == "stdio" else "",
        args=payload.args if payload.type == "stdio" else [],
        env=encrypt_secret_map(payload.env if payload.type == "stdio" else {}),
        url=payload.url if payload.type != "stdio" else "",
        headers=encrypt_secret_map(payload.headers if payload.type != "stdio" else {}),
        disabled=payload.disabled,
        extra=payload.extra,
        sort_order=len(existing),
    )
    db.add(record)
    db.flush()
    record_audit_event(
        db=db,
        action="mcp.create",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="mcp_server",
        resource_id=record.id,
        metadata={"name": record.name, "transport": record.transport},
    )
    db.commit()
    db.refresh(record)
    return _to_server_response(record)


@router.put(
    "/servers/{server_id}", response_model=McpServerResponse, status_code=status.HTTP_200_OK
)
def update_mcp_server(
    server_id: str,
    payload: McpServerPayload,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> McpServerResponse:
    """Updates an existing MCP server configuration by ID within the active workspace."""
    payload = _apply_stdio_policy(payload, ctx)
    record = (
        db.query(McpServer)
        .filter(McpServer.id == server_id, McpServer.workspace_id == ctx.workspace_id)
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MCP server '{server_id}' not found.",
        )

    siblings = _query_scoped_servers(db, record.agent_id, workspace_id=ctx.workspace_id)
    if any(s.id != server_id and s.name == payload.name for s in siblings):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MCP server '{payload.name}' already exists.",
        )

    plain_env, plain_headers = _stored_secrets(payload, record)
    record.name = payload.name
    record.transport = payload.type
    record.command = payload.command if payload.type == "stdio" else ""
    record.args = payload.args if payload.type == "stdio" else []
    record.env = encrypt_secret_map(plain_env)
    record.url = payload.url if payload.type != "stdio" else ""
    record.headers = encrypt_secret_map(plain_headers)
    record.disabled = payload.disabled
    record.extra = payload.extra
    record_audit_event(
        db,
        "mcp.update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="mcp_server",
        resource_id=record.id,
        metadata={"name": record.name, "transport": record.transport, "disabled": record.disabled},
    )

    db.commit()
    db.refresh(record)
    return _to_server_response(record)


@router.delete("/servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mcp_server(
    server_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Deletes an MCP server configuration permanently from the active workspace."""
    record = (
        db.query(McpServer)
        .filter(McpServer.id == server_id, McpServer.workspace_id == ctx.workspace_id)
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MCP server '{server_id}' not found.",
        )

    record_audit_event(
        db=db,
        action="mcp.delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="mcp_server",
        resource_id=record.id,
        metadata={"name": record.name},
    )
    db.delete(record)
    db.commit()


@router.get("/catalog", response_model=McpCatalogResponse, status_code=status.HTTP_200_OK)
def get_mcp_catalog(
    _ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_READ.value))],
) -> McpCatalogResponse:
    """Lists the approved local (stdio) servers and the platform's stdio policy.

    Args:
        _ctx (AuthContext): Caller context (authentication only).

    Returns:
        McpCatalogResponse: Stdio mode and catalog entries.
    """
    return McpCatalogResponse(
        stdio_mode=current_stdio_mode(),
        servers=[
            McpCatalogServer(
                id=entry.id,
                name=entry.name,
                description=entry.description,
                package=entry.package,
                needs_network=entry.needs_network,
                env=[
                    McpCatalogEnvVar(name=var.name, label=var.label, required=var.required)
                    for var in entry.env
                ],
                homepage=entry.homepage,
            )
            for entry in CATALOG
        ],
    )


@router.post("/test", response_model=McpTestResponse, status_code=status.HTTP_200_OK)
async def test_mcp_server_connection(
    payload: McpServerPayload,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> McpTestResponse:
    """Tests a live MCP server connection and returns handshake status and discovered tools.

    Args:
        payload (McpServerPayload): MCP server configuration to probe (masked secret values of
            a saved server are replaced by the stored ones).
        ctx (AuthContext): Caller context; only servers of its workspace are read or updated.
        db (Session): Database session dependency.

    Returns:
        McpTestResponse: Diagnostic result indicating whether the server is reachable and active.
    """
    payload = _apply_stdio_policy(payload, ctx)
    # [Tenant Isolation] A saved server is only read from, and updated in, the caller's workspace
    record = (
        db.query(McpServer)
        .filter(McpServer.id == payload.id, McpServer.workspace_id == ctx.workspace_id)
        .first()
        if payload.id
        else None
    )
    plain_env, plain_headers = _stored_secrets(payload, record)
    probe_payload = payload.model_copy(update={"env": plain_env, "headers": plain_headers})
    result = await probe_mcp_server(probe_payload, workspace_id=ctx.workspace_id)

    # [Status Persistence] Persist live test result if testing an existing saved server
    if record and (
        record.name == payload.name
        and record.transport == payload.type
        and (record.command or "") == (payload.command if payload.type == "stdio" else "")
        and (record.args or []) == (payload.args if payload.type == "stdio" else [])
        and decrypt_secret_map(record.env) == plain_env
        and (record.url or "") == (payload.url if payload.type != "stdio" else "")
        and decrypt_secret_map(record.headers) == plain_headers
    ):
        record.connection_status = result.status
        record.connection_message = result.message
        record.tools_count = result.tools_count
        record.discovered_tools = [t.model_dump() for t in result.tool_details]
        record.latency_ms = result.latency_ms
        db.commit()

    return result
