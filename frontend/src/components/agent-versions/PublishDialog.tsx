import React, { useState } from "react";
import { Loader2, Rocket } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { PublishEvalReminder } from "@/components/evals/PublishEvalReminder";

interface PublishDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Number the new version will get. */
  nextNumber: number;
  /** Whether the form has edits that are saved before publishing. */
  savesFormFirst?: boolean;
  isPublishing: boolean;
  /** Agent being published; shows how its draft did in evaluations. */
  agentId?: string | null;
  onPublish: (note: string) => void;
}

/**
 * Asks for a required release note before freezing the draft into a new version, so the
 * history always says what each version changed.
 */
export const PublishDialog: React.FC<PublishDialogProps> = ({
  open,
  onOpenChange,
  nextNumber,
  savesFormFirst = false,
  isPublishing,
  agentId = null,
  onPublish,
}) => {
  const [note, setNote] = useState("");
  const trimmedNote = note.trim();

  const handleOpenChange = (next: boolean) => {
    if (!next) setNote("");
    onOpenChange(next);
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="text-sm">Publish version {nextNumber}</DialogTitle>
          <DialogDescription className="text-xs">
            {savesFormFirst ? "Your edits are saved, then frozen" : "The draft is frozen"} into
            v{nextNumber}, with its skills and the current version of each sub-agent. Chat users
            get it right away; you can roll back at any time.
          </DialogDescription>
        </DialogHeader>
        {open && agentId && <PublishEvalReminder agentId={agentId} savesFormFirst={savesFormFirst} />}
        <div className="space-y-1.5">
          <Label htmlFor="publish-note" className="text-xs">
            What changed? <span className="text-red-600">*</span>
          </Label>
          <Textarea
            id="publish-note"
            autoFocus
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={500}
            rows={3}
            placeholder="e.g. Stricter instructions on sources"
            className="text-xs"
          />
          <p className="text-[11px] text-zinc-500">Required. Shown in the version history.</p>
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" className="text-xs" onClick={() => handleOpenChange(false)}>
            Cancel
          </Button>
          <Button
            size="sm"
            className="text-xs gap-1.5"
            disabled={isPublishing || !trimmedNote}
            onClick={() => onPublish(trimmedNote)}
          >
            {isPublishing ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Rocket className="w-3.5 h-3.5" />
            )}
            Publish v{nextNumber}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
