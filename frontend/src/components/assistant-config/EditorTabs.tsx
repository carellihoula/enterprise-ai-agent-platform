import React from "react";
import { FlaskConical, History, SlidersHorizontal } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";

export type EditorTab = "config" | "versions" | "evaluations";

interface EditorTabsProps {
  tab: EditorTab;
  onChange: (tab: EditorTab) => void;
  /** Number of published versions, shown on the Versions tab. */
  versionCount?: number;
  /** Whether the Evaluations tab is offered. */
  showEvaluations?: boolean;
}

/**
 * Switches the agent editor between its configuration form, its version history and its
 * evaluations.
 */
export const EditorTabs: React.FC<EditorTabsProps> = ({ tab, onChange, versionCount, showEvaluations = false }) => (
  <TabsList>
    <TabsTrigger active={tab === "config"} onClick={() => onChange("config")}>
      <SlidersHorizontal className="w-3.5 h-3.5" /> Configuration
    </TabsTrigger>
    <TabsTrigger active={tab === "versions"} onClick={() => onChange("versions")}>
      <History className="w-3.5 h-3.5" /> Versions{versionCount ? ` (${versionCount})` : ""}
    </TabsTrigger>
    {showEvaluations && (
      <TabsTrigger active={tab === "evaluations"} onClick={() => onChange("evaluations")}>
        <FlaskConical className="w-3.5 h-3.5" /> Evaluations
      </TabsTrigger>
    )}
  </TabsList>
);
