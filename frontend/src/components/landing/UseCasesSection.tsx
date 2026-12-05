"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils";
import { LandingSection } from "./LandingPrimitives";
import { USE_CASES } from "./landingContent";

/**
 * Department picker showing a typical request, the tools involved and what the agent does.
 */
export const UseCasesSection: React.FC = () => {
  const [activeId, setActiveId] = useState(USE_CASES[0].id);
  const active = USE_CASES.find((useCase) => useCase.id === activeId) ?? USE_CASES[0];

  return (
    <LandingSection
      id="use-cases"
      label="Use cases"
      title="Same platform. Different job every time."
      description="Governance, memory and cost tracking stay the same. Only the instructions and the tools change."
      alt
    >
      <div className="grid overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface) lg:grid-cols-[220px_1fr]">
        <div
          role="tablist"
          aria-label="Use cases"
          className="flex overflow-x-auto border-b border-(--lp-border) lg:flex-col lg:border-b-0 lg:border-r"
        >
          {USE_CASES.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={id === activeId}
              onClick={() => setActiveId(id)}
              className={cn(
                "flex shrink-0 items-center gap-2.5 px-5 py-3.5 text-left text-[14px] transition-colors cursor-pointer lg:border-b lg:border-(--lp-border)",
                id === activeId
                  ? "bg-(--lp-bg-alt) font-medium text-(--lp-fg)"
                  : "text-(--lp-muted) hover:text-(--lp-fg)",
              )}
            >
              <Icon className={cn("h-4 w-4", id === activeId && "text-(--lp-accent)")} />
              {label}
            </button>
          ))}
        </div>

        <div className="p-6 sm:p-8" aria-live="polite">
          <h3 className="max-w-xl text-xl font-semibold tracking-tight text-balance sm:text-2xl">
            {active.headline}
          </h3>
          <div className="mt-6 space-y-4">
            <div>
              <p className="font-mono text-[11px] text-(--lp-subtle)">request</p>
              <p className="mt-1 text-[15px]">“{active.prompt}”</p>
            </div>
            <div>
              <p className="font-mono text-[11px] text-(--lp-subtle)">tools</p>
              <ul className="mt-1.5 flex flex-wrap gap-2">
                {active.tools.map((tool) => (
                  <li
                    key={tool}
                    className="rounded border border-(--lp-border) bg-(--lp-bg-alt) px-2 py-0.5 font-mono text-[12px]"
                  >
                    {tool}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="font-mono text-[11px] text-(--lp-subtle)">result</p>
              <p className="mt-1 text-[15px] leading-relaxed text-(--lp-muted)">{active.outcome}</p>
            </div>
          </div>
        </div>
      </div>
    </LandingSection>
  );
};
