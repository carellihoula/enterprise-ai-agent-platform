import React from "react";
import { Session } from "@/types/chat";
import {
  Home,
  Bot,
  Workflow,
  Wrench,
  Network,
  Cpu,
  Code2,
  Activity,
  BarChart3,
  Settings,
  Sparkles,
  GitFork,
  FlaskConical,
} from "lucide-react";

export type NavTabId =
  | "home"
  | "agents"
  | "subagents"
  | "evaluations"
  | "workflows"
  | "skills"
  | "tools"
  | "mcp"
  | "models"
  | "chat"
  | "api"
  | "logs"
  | "usage"
  | "settings"
  | "profile";

export interface NavItem {
  id: NavTabId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  /** RBAC permission required to see the entry; omitted entries are always visible. */
  requiredPermission?: string;
}

export interface SidebarProps {
  activeTab: NavTabId;
  onSelectTab: (tab: NavTabId) => void;
  sessions: Session[];
  currentSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewSession: () => void;
  onDeleteSession: (sessionId: string, e: React.MouseEvent) => void;
  isLoadingSessions: boolean;
  onOpenSettings: () => void;
  onToggleSidebar?: () => void;
  onOpenCommandPalette?: () => void;
}

export const WORKSPACE_ITEMS: NavItem[] = [
  { id: "home", label: "Home", icon: Home },
  { id: "agents", label: "Agents", icon: Bot },
  { id: "subagents", label: "Sub-agents", icon: GitFork },
  { id: "workflows", label: "Workflows", icon: Workflow },
  { id: "skills", label: "Skills", icon: Sparkles },
  { id: "tools", label: "Tools", icon: Wrench },
  { id: "mcp", label: "MCP", icon: Network },
  { id: "models", label: "Models", icon: Cpu },
  { id: "chat", label: "Playground", icon: Bot },
  { id: "evaluations", label: "Evaluations", icon: FlaskConical },
  { id: "settings", label: "Settings", icon: Settings },
];

export const DEVELOPER_ITEMS: NavItem[] = [
  { id: "api", label: "API Keys", icon: Code2 },
  { id: "logs", label: "Logs & Traces", icon: Activity, requiredPermission: "observability:read" },
  { id: "usage", label: "Usage", icon: BarChart3, requiredPermission: "observability:read" },
];
