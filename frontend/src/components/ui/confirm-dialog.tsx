"use client";

import React, { useCallback, useState } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";

export interface ConfirmRequest {
  /** Question shown as the title, e.g. "Delete Research?". */
  title: string;
  /** What is lost, and whether it can be undone. */
  description: string;
  /** Label of the destructive button. Defaults to "Delete". */
  confirmLabel?: string;
  /** Performs the action; the dialog stays open and shows the error if it throws. */
  onConfirm: () => Promise<unknown> | unknown;
}

interface ConfirmDialogProps {
  request: ConfirmRequest | null;
  onClose: () => void;
}

/**
 * Asks the user to confirm a destructive action before running it.
 */
export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({ request, onClose }) => {
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    if (isRunning) return;
    setError(null);
    onClose();
  };

  const confirm = async () => {
    if (!request) return;
    setIsRunning(true);
    setError(null);
    try {
      await request.onConfirm();
      setIsRunning(false);
      onClose();
    } catch (err) {
      // [Feedback] Keep the dialog open so the user sees why nothing was deleted
      setError(err instanceof Error ? err.message : "The action failed.");
      setIsRunning(false);
    }
  };

  return (
    <GenericModal
      isOpen={request !== null}
      onClose={close}
      title={request?.title ?? ""}
      description={request?.description}
      icon={<Trash2 className="h-4 w-4 text-red-600" />}
      footer={
        <>
          <Button type="button" size="sm" variant="outline" onClick={close} disabled={isRunning}>
            Cancel
          </Button>
          <Button
            type="button"
            size="sm"
            variant="destructive"
            onClick={() => void confirm()}
            disabled={isRunning}
            className="gap-1.5"
          >
            {isRunning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {request?.confirmLabel ?? "Delete"}
          </Button>
        </>
      }
    >
      {error ? <p className="text-xs text-rose-600">{error}</p> : null}
    </GenericModal>
  );
};

/**
 * Holds one pending confirmation: call `ask` from a delete button and render `dialog` once.
 *
 * @returns `ask` to open the dialog with a request, and the `dialog` element to render.
 */
export function useConfirmDialog() {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  const ask = useCallback((next: ConfirmRequest) => setRequest(next), []);
  const dialog = <ConfirmDialog request={request} onClose={() => setRequest(null)} />;
  return { ask, dialog };
}
