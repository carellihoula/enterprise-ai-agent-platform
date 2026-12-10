import React from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export interface PendingAction {
  title: string;
  description: string;
  confirmLabel: string;
  run: () => Promise<unknown>;
}

interface ConfirmActionDialogProps {
  action: PendingAction | null;
  isRunning: boolean;
  onCancel: () => void;
  onConfirm: (action: PendingAction) => void;
}

/**
 * Confirmation step for versioning actions that change what users get or replace the draft.
 */
export const ConfirmActionDialog: React.FC<ConfirmActionDialogProps> = ({
  action,
  isRunning,
  onCancel,
  onConfirm,
}) => (
  <Dialog open={action !== null} onOpenChange={(open) => !open && onCancel()}>
    <DialogContent className="max-w-md">
      <DialogHeader>
        <DialogTitle className="text-sm">{action?.title}</DialogTitle>
        <DialogDescription className="text-xs">{action?.description}</DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <Button variant="outline" size="sm" className="text-xs" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          size="sm"
          className="text-xs gap-1.5"
          disabled={isRunning}
          onClick={() => action && onConfirm(action)}
        >
          {isRunning && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          {action?.confirmLabel}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
);
