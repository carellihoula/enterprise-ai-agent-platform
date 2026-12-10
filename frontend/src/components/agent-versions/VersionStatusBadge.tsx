import React from "react";
import { CircleDot, GitCommitHorizontal, PencilLine } from "lucide-react";
import { cn } from "@/lib/utils";

interface VersionStatusBadgeProps {
  /** Number of the version served to chat; null while the agent was never published. */
  activeVersionNumber?: number | null;
  hasUnpublishedChanges?: boolean;
  className?: string;
}

/**
 * Small pill telling which configuration chat users get: the draft (never published), a
 * published version, or a published version with draft edits waiting to be published.
 */
export const VersionStatusBadge: React.FC<VersionStatusBadgeProps> = ({
  activeVersionNumber,
  hasUnpublishedChanges = false,
  className,
}) => {
  const base =
    "inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.2 rounded-full border shrink-0";
  if (activeVersionNumber == null) {
    return (
      <span
        title="Never published: chat users get the draft and every saved edit applies at once."
        className={cn(base, "bg-zinc-50 text-zinc-500 border-zinc-200 border-dashed", className)}
      >
        <PencilLine className="w-2.5 h-2.5" />
        Unpublished
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 shrink-0">
      <span
        title={`Chat users get version ${activeVersionNumber}.`}
        className={cn(base, "bg-zinc-100 text-zinc-800 border-zinc-200", className)}
      >
        <GitCommitHorizontal className="w-2.5 h-2.5" />v{activeVersionNumber}
      </span>
      {hasUnpublishedChanges && (
        <span
          title="The draft has changes that chat users do not get until you publish them."
          className={cn(base, "bg-amber-50 text-amber-800 border-amber-200", className)}
        >
          <CircleDot className="w-2.5 h-2.5" />
          Draft changes
        </span>
      )}
    </span>
  );
};
