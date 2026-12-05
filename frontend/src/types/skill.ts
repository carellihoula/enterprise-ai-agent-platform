/**
 * Types for workspace skills: reusable instructions agents load on demand.
 */

/** A text file attached to a skill (template, example, reference sheet). */
export interface SkillResource {
  filename: string;
  content: string;
}

export interface Skill {
  id: string;
  /** Slug unique in the workspace, e.g. "meeting-minutes". */
  name: string;
  /** When the skill applies; agents read it to decide to load the skill. */
  description: string;
  /** Full Markdown instructions loaded by the agent. */
  instructions: string;
  resources: SkillResource[];
  agent_count: number;
  created_by: string | null;
  can_edit: boolean;
  created_at: string;
  updated_at: string;
}

export interface SkillPayload {
  name: string;
  description: string;
  instructions: string;
  resources: SkillResource[];
}
