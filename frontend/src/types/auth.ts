/**
 * Type definitions for Authentication, Multi-Tenant Workspaces, RBAC, API Keys, and Audit Logs.
 */

export type WorkspaceRole = "owner" | "admin" | "builder" | "member" | "viewer";

export interface UserSummary {
  id: string;
  email: string;
  full_name?: string | null;
  is_superadmin: boolean;
  /** Operator, or owner/admin of the self-hosted organization: sees Settings > Instance. */
  is_instance_admin?: boolean;
  auth_provider: string;
  has_password?: boolean;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  plan_tier: string;
  role: WorkspaceRole | string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
  active_workspace_id: string;
  workspaces: WorkspaceSummary[];
}

export interface RegisterResponse {
  verification_required: boolean;
  email: string;
  message: string;
}

export interface AuthMeResponse {
  user: UserSummary;
  active_workspace_id: string;
  active_role: string;
  permissions: string[];
  workspaces: WorkspaceSummary[];
}

export interface BootstrapStatusResponse {
  needs_setup: boolean;
  /** `self_hosted` instances skip the marketing page and offer a first-run setup. */
  deployment_mode?: "saas" | "self_hosted";
  /** Label of the enterprise sign-in button; null when single sign-on is not set up. */
  sso_label?: string | null;
  /** Social sign-in providers that are configured (`google`, `github`, `microsoft`). */
  social_providers?: string[];
  auth_mode: string;
  allow_public_signup: boolean;
}

export interface WorkspaceMemberDto {
  user_id: string;
  email: string;
  full_name?: string | null;
  role: string;
  joined_at: string;
}

export interface InvitationDto {
  id: string;
  workspace_id: string;
  email: string;
  role: string;
  invite_token: string;
  expires_at: string;
  /** False when no email server is configured: the link must be shared by hand. */
  email_sent?: boolean;
}

export interface InvitationPreviewResponse {
  workspace_name: string;
  email: string;
  role: string;
}

export interface ApiKeyDto {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  expires_at?: string | null;
  last_used_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
}

export interface ApiKeyCreatedDto extends ApiKeyDto {
  raw_key: string;
}

export interface AuditLogDto {
  id: string;
  action: string;
  actor_user_id?: string | null;
  resource_type?: string | null;
  resource_id?: string | null;
  metadata_json: Record<string, unknown>;
  ip_address?: string | null;
  created_at: string;
}

export interface WorkspaceGroupDto {
  id: string;
  workspace_id: string;
  name: string;
  description?: string | null;
  member_user_ids: string[];
  created_at: string;
}
