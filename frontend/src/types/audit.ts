/**
 * Audit log types, mirroring `backend/app/api/v1/audit_logs.py`.
 */

/** One recorded action, with who did it (absent for the system or a deleted account). */
export interface AuditLogEntry {
  id: string;
  action: string;
  actor_user_id: string | null;
  actor_name: string | null;
  actor_email: string | null;
  resource_type: string | null;
  resource_id: string | null;
  metadata_json: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

/** One page of events, newest first. */
export interface AuditLogPage {
  items: AuditLogEntry[];
  next_cursor: string | null;
}

/** Someone who appears in the log, for the person filter. */
export interface AuditActor {
  id: string;
  name: string | null;
  email: string;
}

/** Period shown, counted back from now. */
export type AuditPeriod = "24h" | "7d" | "30d" | "90d" | "all";

/** What the administrator is looking at; also what an export contains. */
export interface AuditFilterState {
  /** Action family such as "agent", or "all". */
  family: string;
  /** Person id, or "all". */
  actorId: string;
  period: AuditPeriod;
}
