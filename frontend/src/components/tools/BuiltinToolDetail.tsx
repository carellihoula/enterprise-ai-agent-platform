import React from "react";
import { BookOpen, Bot, KeyRound, ListChecks, MessageSquareQuote, Play, ShieldCheck, SlidersHorizontal } from "lucide-react";
import type { BuiltinToolDescriptor } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { BackButton } from "@/components/evals/BackButton";
import { DocSection } from "./DocSection";
import { ToolParametersTable } from "./ToolParametersTable";
import { ToolTryPanel } from "./ToolTryPanel";
import { ToolIcon } from "./toolIcons";

interface BuiltinToolDetailProps {
  tool: BuiltinToolDescriptor;
  onBack: () => void;
}

/**
 * Detail page of a built-in tool: what it is for, how agents use it, its arguments and limits,
 * and a panel to try it.
 */
export const BuiltinToolDetail: React.FC<BuiltinToolDetailProps> = ({ tool, onBack }) => {
  const doc = tool.doc;
  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="rounded-lg bg-primary/10 p-2.5 text-primary">
              <ToolIcon name={tool.name} className="h-5 w-5" />
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-xl font-bold tracking-tight text-zinc-900">{tool.name}</h1>
                <Badge variant="outline" className="text-xs">{tool.category}</Badge>
              </div>
              <p className="text-sm text-zinc-500">{doc?.summary ?? tool.description}</p>
            </div>
          </div>
          <BackButton label="Back to Built-in Tools" onClick={onBack} />
        </header>

        <DocSection title="What it does" icon={BookOpen}>
          <p className="text-sm leading-relaxed text-zinc-600">{doc?.overview ?? tool.description}</p>
        </DocSection>
        <DocSection title="When agents use it" icon={ListChecks} items={doc?.use_cases} />
        {doc && doc.example_prompts.length > 0 && (
          <DocSection title="Requests that trigger it" icon={MessageSquareQuote}>
            <div className="flex flex-wrap gap-2">
              {doc.example_prompts.map((prompt) => (
                <span key={prompt} className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-xs text-zinc-700">
                  &ldquo;{prompt}&rdquo;
                </span>
              ))}
            </div>
          </DocSection>
        )}
        <DocSection title="Requirements" icon={KeyRound} items={doc?.requirements} />
        <DocSection title="Limits and safety" icon={ShieldCheck} items={doc?.limits} />
        <DocSection title="Arguments" icon={SlidersHorizontal}>
          <ToolParametersTable schema={tool.parameters_schema} />
        </DocSection>
        <DocSection title="What the model reads" icon={Bot}>
          <p className="text-xs text-zinc-500">
            The description below is sent to the model with the tool; it decides from it when to call the tool.
          </p>
          <p className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 font-mono text-xs leading-relaxed text-zinc-700">
            {tool.description}
          </p>
        </DocSection>
        <DocSection title="Try it" icon={Play}>
          <ToolTryPanel tool={tool} />
        </DocSection>
      </div>
    </div>
  );
};
