import React from "react";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { landingSerif } from "./landingFonts";

/**
 * Serif italic accent for a single word or short phrase inside a headline.
 */
export const Em: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <em className={cn(landingSerif.className, "font-normal italic tracking-normal text-(--lp-accent)")}>
    {children}
  </em>
);

/**
 * Small uppercase monospace label, used for eyebrows and metadata.
 */
export const MonoLabel: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className,
}) => (
  <p className={cn("font-mono text-[11px] uppercase tracking-[0.16em] text-(--lp-accent)", className)}>
    {children}
  </p>
);

interface LandingSectionProps {
  id?: string;
  label: string;
  title: React.ReactNode;
  description?: string;
  /** Optional link shown at the right of the heading, e.g. "All options". */
  aside?: { label: string; href: string };
  alt?: boolean;
  children: React.ReactNode;
}

/**
 * Framed section with a left-aligned heading, separated from its neighbours by a hairline.
 */
export const LandingSection: React.FC<LandingSectionProps> = ({
  id,
  label,
  title,
  description,
  aside,
  alt = false,
  children,
}) => (
  <section
    id={id}
    className={cn("scroll-mt-16 border-t border-(--lp-border) py-20 sm:py-24", alt && "bg-(--lp-bg-alt)")}
  >
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-2xl">
          <MonoLabel>{label}</MonoLabel>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-balance sm:text-[40px] sm:leading-[1.1]">
            {title}
          </h2>
          {description && (
            <p className="mt-4 text-base leading-relaxed text-(--lp-muted) text-pretty">{description}</p>
          )}
        </div>
        {aside && (
          <a
            href={aside.href}
            className="inline-flex shrink-0 items-center gap-1.5 font-mono text-xs text-(--lp-muted) hover:text-(--lp-fg)"
          >
            {aside.label}
            <ArrowRight className="h-3 w-3" />
          </a>
        )}
      </div>
      <div className="mt-12">{children}</div>
    </div>
  </section>
);

interface LandingButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: "primary" | "secondary";
}

/**
 * Monospace call-to-action button in the landing's accent or outline style.
 */
export const LandingButton: React.FC<LandingButtonProps> = ({
  tone = "primary",
  className,
  ...props
}) => (
  <Button
    className={cn(
      "h-11 rounded-md px-5 font-mono text-[13px] font-medium shadow-none",
      tone === "primary"
        ? "bg-(--lp-accent) text-(--lp-accent-fg) hover:opacity-90"
        : "border border-(--lp-border-strong) bg-transparent text-(--lp-fg) hover:bg-(--lp-bg-alt)",
      className,
    )}
    {...props}
  />
);
