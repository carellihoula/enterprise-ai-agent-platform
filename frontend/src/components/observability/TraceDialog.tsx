"use client";

import React from "react";
import { Loader2 } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useTrace } from "@/hooks/useTrace";
import { TraceWaterfall } from "./TraceWaterfall";

interface TraceDialogProps {
  traceId: string | null;
  onClose: () => void;
}

/**
 * Modal showing the span waterfall of one chat turn.
 */
export const TraceDialog: React.FC<TraceDialogProps> = ({ traceId, onClose }) => {
  const { spans, isLoading, error } = useTrace(traceId);

  return (
    <Dialog open={traceId !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-base">Trace</DialogTitle>
          <DialogDescription className="font-mono text-[11px]">{traceId}</DialogDescription>
        </DialogHeader>
        {isLoading && (
          <div className="flex items-center gap-2 py-8 justify-center text-xs text-zinc-500">
            <Loader2 className="w-4 h-4 animate-spin" />
            Loading spans...
          </div>
        )}
        {!isLoading && error && <p className="py-6 text-center text-xs text-rose-600">{error}</p>}
        {!isLoading && !error && <TraceWaterfall spans={spans} />}
      </DialogContent>
    </Dialog>
  );
};
