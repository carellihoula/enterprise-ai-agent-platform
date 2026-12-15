"use client";

import React, { useRef } from "react";
import { AlertTriangle, Braces, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { WorkflowAgentOption } from "@/types/workflow";
import { PROMPT_VARIABLES, type FlowNode, type StepNodeData } from "./graph";

interface StepInspectorProps {
  step: FlowNode;
  stepNumber: number | undefined;
  agents: WorkflowAgentOption[];
  onChange: (patch: Partial<StepNodeData>) => void;
  onRemove: () => void;
  onOpenAgents?: () => void;
}

/**
 * Settings of the selected step: the agent that runs it and the instructions it receives.
 */
export const StepInspector: React.FC<StepInspectorProps> = ({
  step,
  stepNumber,
  agents,
  onChange,
  onRemove,
  onOpenAgents,
}) => {
  const promptRef = useRef<HTMLTextAreaElement>(null);
  const prompt = step.data.prompt ?? "";
  const agent = agents.find((option) => option.id === step.data.agent_id);
  const earlierSteps = stepNumber ? Array.from({ length: stepNumber - 1 }, (_, index) => index + 1) : [];

  const insert = (token: string) => {
    const field = promptRef.current;
    const at = field ? field.selectionStart : prompt.length;
    const end = field ? field.selectionEnd : prompt.length;
    onChange({ prompt: `${prompt.slice(0, at)}${token}${prompt.slice(end)}` });
    requestAnimationFrame(() => {
      field?.focus();
      field?.setSelectionRange(at + token.length, at + token.length);
    });
  };

  return (
    <div className="space-y-5 p-4">
      <div>
        <p className="text-[10px] font-medium uppercase tracking-wide text-zinc-400">
          {stepNumber ? `Step ${stepNumber}` : "Step not linked to the chain"}
        </p>
        <p className="text-sm font-semibold text-zinc-900">{agent?.name ?? "Choose an agent"}</p>
      </div>

      <div className="space-y-1.5">
        <Label className="text-xs font-medium text-zinc-700">Agent</Label>
        <Select value={step.data.agent_id ?? ""} onValueChange={(value) => onChange({ agent_id: value })}>
          <SelectTrigger className="h-9 text-xs">
            <SelectValue placeholder="Choose an agent" />
          </SelectTrigger>
          <SelectContent>
            {agents.map((option) => (
              <SelectItem key={option.id} value={option.id} className="text-xs">
                {option.name}
                {!option.published && <span className="ml-1.5 text-zinc-400">(not published)</span>}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {agents.length === 0 && (
          <p className="text-[11px] text-zinc-500">
            No agent yet.{" "}
            {onOpenAgents && (
              <button type="button" onClick={onOpenAgents} className="font-medium text-zinc-900 underline">
                Create one
              </button>
            )}
          </p>
        )}
        {agent && !agent.published && (
          <p className="flex items-start gap-1.5 text-[11px] text-amber-700">
            <AlertTriangle className="mt-px h-3 w-3 shrink-0" />
            Publish this agent before running the workflow: workflows use the published version.
          </p>
        )}
      </div>

      <div className="space-y-1.5">
        <Label className="text-xs font-medium text-zinc-700">Instructions for this step</Label>
        <Textarea
          ref={promptRef}
          value={prompt}
          maxLength={20000}
          rows={8}
          onChange={(event) => onChange({ prompt: event.target.value })}
          placeholder={"e.g. Summarize this support ticket in 3 bullet points:\n\n{{previous}}"}
          className="text-xs leading-relaxed"
        />
        <p className="text-[11px] text-zinc-500">
          Left empty, the step receives the answers of the steps linked into it (the run input
          when it follows Start). Several answers arrive one after the other, each under its step name.
        </p>
        <div className="flex flex-wrap gap-1.5 pt-1">
          {[...PROMPT_VARIABLES, ...earlierSteps.map((n) => ({ token: `{{step_${n}}}`, label: `Answer of step ${n}` }))].map(
            (variable) => (
              <button
                key={variable.token}
                type="button"
                onClick={() => insert(variable.token)}
                title={variable.label}
                className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1 font-mono text-[10px] text-zinc-700 hover:border-zinc-300 hover:bg-white"
              >
                <Braces className="h-3 w-3 text-zinc-400" />
                {variable.token}
              </button>
            ),
          )}
        </div>
      </div>

      <Button variant="outline" size="sm" onClick={onRemove} className="w-full text-xs text-rose-600 hover:text-rose-700">
        <Trash2 className="h-3.5 w-3.5" />
        Remove this step
      </Button>
    </div>
  );
};
