"use client";

import React from "react";
import { CheckCircle2, Circle, Loader2, MinusCircle, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import type { WorkflowStepStatus } from "@/types/workflow";

interface StepStatusIconProps {
  status: WorkflowStepStatus;
  className?: string;
}

/**
 * Small icon showing where a step of a run stands.
 */
export const StepStatusIcon: React.FC<StepStatusIconProps> = ({ status, className }) => {
  const base = cn("h-4 w-4 shrink-0", className);
  if (status === "running") return <Loader2 className={cn(base, "animate-spin text-blue-600")} aria-label="Running" />;
  if (status === "completed") return <CheckCircle2 className={cn(base, "text-emerald-600")} aria-label="Completed" />;
  if (status === "failed") return <XCircle className={cn(base, "text-rose-600")} aria-label="Failed" />;
  if (status === "skipped") return <MinusCircle className={cn(base, "text-zinc-400")} aria-label="Skipped" />;
  return <Circle className={cn(base, "text-zinc-300")} aria-label="Waiting" />;
};
