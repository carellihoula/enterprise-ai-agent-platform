import React from "react";
import { PencilLine, Radio } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SimpleTooltip } from "@/components/ui/tooltip";

interface DraftModeToggleProps {
  liveVersionNumber: number;
  hasUnpublishedChanges: boolean;
  testDraft: boolean;
  onChange: (testDraft: boolean) => void;
}

/**
 * Chooses what the playground runs for an agent's editor: the live version users get, or
 * the draft with unpublished changes.
 */
export const DraftModeToggle: React.FC<DraftModeToggleProps> = ({
  liveVersionNumber,
  hasUnpublishedChanges,
  testDraft,
  onChange,
}) => (
  <SimpleTooltip content="Only you see draft answers; users keep the live version">
    <div>
      <TabsList className="p-0.5">
        <TabsTrigger
          active={!testDraft}
          onClick={() => onChange(false)}
          className="h-6 text-[11px] px-2 gap-1"
        >
          <Radio className="w-3 h-3" /> Live v{liveVersionNumber}
        </TabsTrigger>
        <TabsTrigger
          active={testDraft}
          onClick={() => onChange(true)}
          className="h-6 text-[11px] px-2 gap-1"
        >
          <PencilLine className="w-3 h-3" /> Draft
          {hasUnpublishedChanges && (
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
          )}
        </TabsTrigger>
      </TabsList>
    </div>
  </SimpleTooltip>
);
