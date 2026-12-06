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
  auth_provider: string;
  last_login_at: string | null;
}

export interface ResetLink {
  url: string;
  expires_in_hours: number;
}
