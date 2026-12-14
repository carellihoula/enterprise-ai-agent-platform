import React from "react";
import { MessageSquarePlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface SwitchAgentDialogProps {
  /** Agent the user picked; the dialog is open while it is set. */
  nextAgentName: string | null;
  currentAgentName?: string;
  onCancel: () => void;
  onConfirm: () => void;
}

/**
 * Warns that a conversation keeps its agent: picking another agent opens a new conversation,
 * and the current one stays in the list to come back to.
 */
export const SwitchAgentDialog: React.FC<SwitchAgentDialogProps> = ({
  nextAgentName,
  currentAgentName,
  onCancel,
  onConfirm,
}) => (
  <Dialog open={nextAgentName !== null} onOpenChange={(open) => !open && onCancel()}>
    <DialogContent className="max-w-md">
      <DialogHeader>
        <DialogTitle className="text-sm">Switch to {nextAgentName}?</DialogTitle>
        <DialogDescription className="text-xs leading-relaxed">
          A conversation always stays with the agent it started with. Switching opens a new
          conversation with {nextAgentName}. This one stays in your conversation list
          {currentAgentName ? ` with ${currentAgentName}` : ""}, and you can come back to it at any time.
        </DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <Button variant="outline" size="sm" className="text-xs" onClick={onCancel}>
          Stay here
        </Button>
        <Button size="sm" className="gap-1.5 text-xs" onClick={onConfirm}>
          <MessageSquarePlus className="h-3.5 w-3.5" /> Start new conversation
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
);
