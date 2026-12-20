/**
 * Types of the instance administration endpoints (`/admin/instance`).
 */

export interface ComponentStatus {
  ok: boolean;
  detail: string;
}

export interface InstanceStatus {
  version: string;
  deployment_mode: string;
  public_url: string;
  database: ComponentStatus;
  cache: ComponentStatus;
  storage: ComponentStatus;
  email: ComponentStatus;
  sso: ComponentStatus;
  /** Free space for uploaded files; absent with S3 storage. */
  disk?: ComponentStatus | null;
  /** Last run of backup.sh; absent outside self-hosted deployments. */
  backup?: ComponentStatus | null;
  users: number;
}

export interface SsoSettings {
  enabled: boolean;
  issuer_url: string;
  client_id: string;
  client_secret: string;
  button_label: string;
  allowed_domains: string[];
}

export interface SsoSettingsResponse extends SsoSettings {
  redirect_uri: string;
  source: "app" | "env";
}

export interface SmtpSettings {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  password: string;
  from_address: string;
  use_tls: boolean;
}

export interface SmtpSettingsResponse extends SmtpSettings {
  source: "app" | "env";
}

export type ExportTool = "langfuse" | "phoenix" | "otlp";

/** Copy of the traces sent to the company's own observability tool (self-hosted only). */
export interface ExportSettings {
  enabled: boolean;
  tool: ExportTool;
  endpoint: string;
  public_key: string;
  secret_key: string;
  api_key: string;
  headers: string;
  include_content: boolean;
}

export interface ExportSettingsResponse extends ExportSettings {
  source: "app" | "env";
}

export interface CheckResult {
  ok: boolean;
  message: string;
}

export interface InstanceUser {
  id: string;
  email: string;
  full_name: string | null;
  is_admin: boolean;
  is_active: boolean;
  email_verified: boolean;
  auth_provider: string;
  last_login_at: string | null;
}

/** What deactivating an account cut off. */
export interface DeactivationResult {
  user: InstanceUser;
  sessions_closed: number;
  api_keys_revoked: number;
  runs_stopped: number;
  /** Agents, skills, knowledge bases and MCP servers handed to a workspace owner or admin. */
  items_transferred: number;
  /** Items left with the account, where nobody else administers the workspace. */
  items_kept: number;
}

/** What deleting an account removed and handed over. */
export interface DeletionResult {
  email: string;
  /** Workspaces only this person used, deleted with the account. */
  workspaces_deleted: number;
  /** Shared workspaces they owned, now owned by another admin. */
  workspaces_transferred: number;
  conversations_deleted: number;
  /** Agents, skills, knowledge bases and MCP servers handed to a workspace owner or admin. */
  items_transferred: number;
}

export interface ResetLink {
  url: string;
  expires_in_hours: number;
}

/** Directory provisioning (SCIM 2.0) state. */
export interface ScimSettings {
  enabled: boolean;
  /** False without a self-hosted organization for provisioned people to join. */
  available: boolean;
  created_at: string | null;
  /** Tenant URL to give the directory. */
  base_url: string;
  /** The new token, returned once when it is created; null otherwise. */
  token: string | null;
}
