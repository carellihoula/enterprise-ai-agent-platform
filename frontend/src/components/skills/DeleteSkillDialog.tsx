import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";
import type { Skill } from "@/types/skill";

interface DeleteSkillDialogProps {
  skill: Skill | null;
  onClose: () => void;
  onConfirm: (skill: Skill) => Promise<unknown>;
}

/**
 * Confirms the deletion of a skill and says how many agents lose it.
 */
export const DeleteSkillDialog: React.FC<DeleteSkillDialogProps> = ({ skill, onClose, onConfirm }) => {
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const confirm = async () => {
    if (!skill) return;
    setIsDeleting(true);
    setError(null);
    try {
      await onConfirm(skill);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete the skill");
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <GenericModal
      isOpen={skill !== null}
      onClose={onClose}
      title="Delete skill"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onClose} className="text-xs">
            Cancel
          </Button>
          <Button
            size="sm"
            disabled={isDeleting}
            onClick={() => void confirm()}
            className="gap-1.5 bg-red-600 text-xs text-white hover:bg-red-700"
          >
            {isDeleting && <Loader2 className="h-3 w-3 animate-spin" />}
            Delete permanently
          </Button>
        </div>
      }
    >
      <p className="text-xs leading-relaxed text-zinc-600">
        <span className="font-mono font-medium text-zinc-900">{skill?.name}</span> and its files will be deleted.
        {skill && skill.agent_count > 0
          ? ` ${skill.agent_count} agent${skill.agent_count === 1 ? "" : "s"} will no longer be able to use it.`
          : " No agent uses it."}
      </p>
      {error && <p className="mt-2 text-[11px] text-red-600">{error}</p>}
    </GenericModal>
  );
};
