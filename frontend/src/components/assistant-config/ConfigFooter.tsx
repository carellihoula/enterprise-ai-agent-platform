import React from "react";
import { Check, Loader2, Plus, Rocket } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ConfigFooterProps {
  isEditing: boolean;
  isSubagent: boolean;
  isSubmitting: boolean;
  canSave: boolean;
  /** Whether saving only updates the draft because a published version is live. */
  savesDraft: boolean;
  onCancel: () => void;
  onSave: () => void;
  /** Opens the publish dialog; only offered when editing an existing agent. */
  onSaveAndPublish?: () => void;
  /** Creates the agent and publishes its first version; only offered for a new agent. */
  onCreateAndPublish?: () => void;
}

/**
 * Bottom actions of the agent editor: cancel, save, and save & publish.
 */
export const ConfigFooter: React.FC<ConfigFooterProps> = ({
  isEditing,
  isSubagent,
  isSubmitting,
  canSave,
  savesDraft,
  onCancel,
  onSave,
  onSaveAndPublish,
  onCreateAndPublish,
}) => {
  const publishAction = onSaveAndPublish ?? onCreateAndPublish;
  const saveLabel = isSubmitting
    ? "Saving..."
    : isEditing
    ? savesDraft
      ? "Save draft"
      : "Save Changes"
    : isSubagent
    ? "Create Sub-agent"
    : onCreateAndPublish
    ? "Save as draft"
    : "Create Agent";

  return (
    <div className="flex items-center justify-end gap-2.5 pt-4 pb-12">
      <Button
        variant="outline"
        size="sm"
        onClick={onCancel}
        className="text-xs rounded-md border-zinc-200 text-zinc-700 hover:bg-zinc-50 shadow-none px-4 py-1.5"
      >
        Cancel
      </Button>

      <Button
        variant={publishAction ? "outline" : "default"}
        size="sm"
        disabled={isSubmitting || !canSave}
        onClick={onSave}
        className={
          publishAction
            ? "text-xs rounded-md border-zinc-200 text-zinc-800 px-4 py-1.5 gap-1.5 shadow-none"
            : "bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 shadow-none transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
        }
      >
        {isSubmitting ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
        ) : isEditing ? (
          <Check className="w-3.5 h-3.5" />
        ) : (
          <Plus className="w-3.5 h-3.5" />
        )}
        <span>{saveLabel}</span>
      </Button>

      {publishAction && (
        <Button
          size="sm"
          disabled={isSubmitting || !canSave}
          onClick={publishAction}
          className="bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 shadow-none disabled:opacity-50 cursor-pointer"
        >
          <Rocket className="w-3.5 h-3.5 text-white" />
          <span>{onSaveAndPublish ? "Save & publish" : "Create & publish"}</span>
        </Button>
      )}
    </div>
  );
};
