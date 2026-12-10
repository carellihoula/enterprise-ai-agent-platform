import React from "react";
import { History, SlidersHorizontal } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";

export type EditorTab = "config" | "versions";

interface EditorTabsProps {
  tab: EditorTab;
  onChange: (tab: EditorTab) => void;
  /** Number of published versions, shown on the Versions tab. */
  versionCount?: number;
}

/**
 * Switches the agent editor between its configuration form and its version history.
 */
export const EditorTabs: React.FC<EditorTabsProps> = ({ tab, onChange, versionCount }) => (
  <TabsList>
    <TabsTrigger active={tab === "config"} onClick={() => onChange("config")}>
      <SlidersHorizontal className="w-3.5 h-3.5" /> Configuration
    </TabsTrigger>
    <TabsTrigger active={tab === "versions"} onClick={() => onChange("versions")}>
      <History className="w-3.5 h-3.5" /> Versions{versionCount ? ` (${versionCount})` : ""}
    </TabsTrigger>
  </TabsList>
);
