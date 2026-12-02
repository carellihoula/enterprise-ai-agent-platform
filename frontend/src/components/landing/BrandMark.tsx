import React from "react";
import { cn } from "@/lib/utils";

interface BrandMarkProps {
  className?: string;
  /** Inverted colors for dark backgrounds. */
  inverted?: boolean;
}

/**
 * Platform logo: three connected nodes, shared with the sign-in screen.
 */
export const BrandMark: React.FC<BrandMarkProps> = ({ className, inverted = false }) => (
  <span
    aria-hidden="true"
    className={cn(
      "grid place-items-center rounded-[10px]",
      inverted ? "bg-white text-zinc-950" : "bg-zinc-950 text-white",
      className ?? "h-8 w-8",
    )}
  >
    <svg
      viewBox="0 0 32 32"
      className="h-[62%] w-[62%]"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M9 22 16 10l7 12" />
      <path d="M9 22h14" />
      <circle cx="16" cy="10" r="3" fill="currentColor" />
      <circle cx="9" cy="22" r="3" fill="currentColor" />
      <circle cx="23" cy="22" r="3" fill="currentColor" />
    </svg>
  </span>
);
