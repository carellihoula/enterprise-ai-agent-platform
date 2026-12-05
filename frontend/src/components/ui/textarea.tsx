import * as React from "react";
import { cn } from "@/lib/utils";

export type TextareaProps = React.TextareaHTMLAttributes<HTMLTextAreaElement>;

/**
 * Reusable shadcn/ui Textarea primitive matching the Input styling.
 *
 * Args:
 *   className (string | undefined): Additional Tailwind CSS classes.
 *
 * Returns:
 *   React.ReactElement: Styled textarea element.
 */
export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn(
        "flex min-h-20 w-full rounded-md border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 shadow-2xs transition-colors placeholder:text-zinc-400 focus-visible:outline-none focus-visible:border-blue-600 focus-visible:ring-3 focus-visible:ring-blue-600/20 disabled:cursor-not-allowed disabled:opacity-50 aria-[invalid=true]:border-rose-600",
        className
      )}
      {...props}
    />
  )
);
Textarea.displayName = "Textarea";
