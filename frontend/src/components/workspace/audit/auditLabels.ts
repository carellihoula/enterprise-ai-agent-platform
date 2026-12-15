/**
 * Plain-language names for audit actions, and the families offered in the filter.
 */

/** Families as recorded in action names (the part before the first dot). */
export const AUDIT_FAMILIES: ReadonlyArray<{ value: string; label: string }> = [
  { value: "auth", label: "Sign-in and profile" },
  { value: "member", label: "Members" },
  { value: "group", label: "Groups" },
  { value: "apikey", label: "API keys" },
  { value: "agent", label: "Agents" },
  { value: "skill", label: "Skills" },
  { value: "knowledge_base", label: "Knowledge bases" },
  { value: "knowledge_document", label: "Knowledge documents" },
  { value: "mcp", label: "MCP servers" },
  { value: "models", label: "Model providers" },
  { value: "observability", label: "Prices" },
  { value: "eval", label: "Evaluations" },
  { value: "workflow", label: "Workflows" },
  { value: "hitl", label: "Tool approvals" },
  { value: "instance", label: "Instance administration" },
  { value: "scim", label: "Directory provisioning" },
  { value: "workspace", label: "Workspace" },
  { value: "audit", label: "Audit log" },
];

const LABELS: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.oidc_login": "Signed in with single sign-on",
  "auth.oauth_github": "Signed in with GitHub",
  "auth.register": "Created an account",
  "auth.email_verified": "Verified their email",
  "auth.password_change": "Changed their password",
  "auth.password_reset_request": "Asked for a password reset",
  "auth.password_reset_complete": "Reset their password",
  "auth.profile_update": "Updated their profile",
  "member.invite": "Invited a member",
  "member.join": "Joined the workspace",
  "member.role_update": "Changed a member's role",
  "member.remove": "Removed a member",
  "group.create": "Created a group",
  "group.members_update": "Changed a group's members",
  "group.delete": "Deleted a group",
  "apikey.create": "Created an API key",
  "apikey.revoke": "Revoked an API key",
  "agent.create": "Created an agent",
  "agent.update": "Edited an agent",
  "agent.share_update": "Changed who can use an agent",
  "agent.delete": "Deleted an agent",
  "agent.version.publish": "Published an agent version",
  "agent.version.activate": "Switched an agent's live version",
  "agent.version.restore": "Restored an agent version",
  "agent.draft.discard": "Discarded an agent draft",
  "skill.created": "Created a skill",
  "skill.imported": "Imported a skill",
  "skill.updated": "Edited a skill",
  "skill.deleted": "Deleted a skill",
  "knowledge_base.created": "Created a knowledge base",
  "knowledge_base.updated": "Changed a knowledge base's settings",
  "knowledge_base.deleted": "Deleted a knowledge base",
  "knowledge_embedding_model.created": "Added an embedding model",
  "knowledge_vision.updated": "Changed page reading settings",
  "knowledge_document.uploaded": "Added a document",
  "knowledge_document.deleted": "Removed a document",
  "mcp.create": "Added an MCP server",
  "mcp.update": "Edited an MCP server",
  "mcp.config_update": "Changed the MCP servers",
  "mcp.delete": "Removed an MCP server",
  "models.provider_config_update": "Changed a model provider",
  "models.custom_provider_create": "Added a custom model provider",
  "observability.model_price_upsert": "Set a model price",
  "observability.model_price_delete": "Removed a model price",
  "eval.dataset.create": "Created an evaluation dataset",
  "eval.dataset.delete": "Deleted an evaluation dataset",
  "eval.run.launch": "Started an evaluation",
  "eval.run.cancel": "Stopped an evaluation",
  "eval.run.delete": "Deleted an evaluation",
  "workflow.create": "Created a workflow",
  "workflow.update": "Edited a workflow",
  "workflow.delete": "Deleted a workflow",
  "workflow.run": "Ran a workflow",
  "hitl.approve": "Approved a tool call",
  "hitl.reject": "Denied a tool call",
  "instance.setup": "Set up the instance",
  "instance.admin_grant": "Granted instance administration",
  "instance.sso_update": "Changed single sign-on",
  "instance.smtp_update": "Changed the email server",
  "instance.scim_token_create": "Created the directory token",
  "instance.scim_token_revoke": "Revoked the directory token",
  "instance.password_reset_link": "Created a password reset link",
  "instance.user_deactivate": "Deactivated an account",
  "instance.user_reactivate": "Reactivated an account",
  "instance.user_delete": "Deleted an account",
  "scim.user_create": "Directory created an account",
  "workspace.create": "Created the workspace",
  "audit.export": "Exported the audit log",
};

/** Actions that remove access or data, shown in red. */
const SENSITIVE = /\.(delete|deleted|remove|revoke|reject|user_deactivate|user_delete|export)$/;

/**
 * Plain-language name of an action; unknown ones fall back to the raw name.
 */
export const actionLabel = (action: string): string => LABELS[action] ?? action;

/**
 * Whether an action removes access or data, or takes data out.
 */
export const isSensitiveAction = (action: string): boolean => SENSITIVE.test(action);
