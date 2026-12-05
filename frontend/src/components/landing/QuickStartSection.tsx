"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "@/lib/utils";
import { LandingSection } from "./LandingPrimitives";
import { QUICK_START } from "./landingContent";

/**
 * Three ways to start (hosted, self-hosted, API) with the actual steps or commands.
 */
export const QuickStartSection: React.FC = () => {
  const [activeId, setActiveId] = useState(QUICK_START[0].id);
  const [copied, setCopied] = useState(false);
  const active = QUICK_START.find((tab) => tab.id === activeId) ?? QUICK_START[0];
  const isCommand = active.lines.some((line) => line.startsWith("$"));

  const copyCommands = async () => {
    // [Usability] Copy only the commands, without prompts or output lines
    const commands = active.lines
      .filter((line) => !line.trimStart().startsWith("→"))
      .map((line) => line.replace(/^\$ /, ""))
      .join("\n");
    try {
      await navigator.clipboard.writeText(commands);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // [Restricted Clipboard] Nothing to do: the text stays selectable
    }
  };

  return (
    <LandingSection
      id="quick-start"
      label="Quick start"
      title="Up and running before your coffee cools."
      aside={{ label: "Deployment options", href: "#deployment" }}
      alt
    >
      <div className="overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface)">
        <div role="tablist" aria-label="Ways to start" className="flex border-b border-(--lp-border)">
          {QUICK_START.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={tab.id === activeId}
              onClick={() => setActiveId(tab.id)}
              className={cn(
                "-mb-px border-b-2 px-5 py-3 font-mono text-[12px] transition-colors cursor-pointer",
                tab.id === activeId
                  ? "border-(--lp-accent) text-(--lp-fg)"
                  : "border-transparent text-(--lp-subtle) hover:text-(--lp-fg)",
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="grid gap-8 p-5 sm:p-8 lg:grid-cols-[1fr_1.6fr]">
          <div>
            <p className="text-lg font-semibold tracking-tight">{active.intro}</p>
            <p className="mt-3 text-[15px] leading-relaxed text-(--lp-muted)">{active.note}</p>
          </div>

          <div className="relative min-w-0 rounded-lg bg-[#1c1917] p-5 text-[#e7e5e4]">
            {isCommand && (
              <button
                type="button"
                onClick={copyCommands}
                aria-label="Copy commands"
                className="absolute right-3 top-3 grid h-8 w-8 place-items-center rounded-md text-[#a8a29e] hover:bg-white/10 hover:text-white cursor-pointer"
              >
                {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
              </button>
            )}
            <pre className="whitespace-pre-wrap break-words pr-8 font-mono text-[12.5px] leading-7">
              {active.lines.map((line, index) => (
                <div
                  key={index}
                  className={cn(
                    line.startsWith("$") && "text-white",
                    line.trimStart().startsWith("→") && "text-[#f59e0b]",
                  )}
                >
                  {line}
                </div>
              ))}
            </pre>
          </div>
        </div>
      </div>
    </LandingSection>
  );
};
