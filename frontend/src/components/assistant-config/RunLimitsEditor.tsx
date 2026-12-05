"use client";

import React from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { AgentRunLimits } from "@/types/agent";

interface RunLimitsEditorProps {
  limits: AgentRunLimits;
  onChange: (limits: AgentRunLimits) => void;
}

/**
 * Parses a typed integer and clamps it into a range.
 *
 * @param raw - Typed text.
 * @param min - Lowest allowed value.
 * @param max - Highest allowed value.
 * @returns The value, or null when the field is empty or not a number.
 */
function parseBounded(raw: string, min: number, max: number): number | null {
  const value = Number.parseInt(raw, 10);
  if (Number.isNaN(value)) return null;
  return Math.min(Math.max(value, min), max);
}

/** Budget of one run of a chat agent: steps, tokens and time. */
export const RunLimitsEditor: React.FC<RunLimitsEditorProps> = ({ limits, onChange }) => (
  <div className="space-y-4 border-b border-zinc-200 pb-6">
    <div>
      <h2 className="text-sm font-semibold tracking-tight text-zinc-900">Run Limits</h2>
      <p className="mt-0.5 text-xs text-zinc-500">
        Budget of one answer. When a limit is reached the agent stops using tools and answers
        with what it found.
      </p>
    </div>
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="space-y-1">
        <Label htmlFor="run-max-steps" className="text-xs font-medium text-zinc-700">
          Maximum steps
        </Label>
        <Input
          id="run-max-steps"
          type="number"
          min={1}
          max={50}
          value={limits.max_steps}
          onChange={(event) =>
            onChange({
              ...limits,
              max_steps: parseBounded(event.target.value, 1, 50) ?? limits.max_steps,
            })
          }
          className="h-8 text-xs"
        />
        <p className="text-[11px] text-zinc-500">Tool-calling rounds (1 to 50).</p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="run-max-tokens" className="text-xs font-medium text-zinc-700">
          Token budget
        </Label>
        <Input
          id="run-max-tokens"
          type="number"
          min={1000}
          placeholder="No limit"
          value={limits.max_tokens ?? ""}
          onChange={(event) =>
            onChange({
              ...limits,
              max_tokens: event.target.value
                ? parseBounded(event.target.value, 1000, 10_000_000)
                : null,
            })
          }
          className="h-8 text-xs"
        />
        <p className="text-[11px] text-zinc-500">Prompt and completion tokens, all steps.</p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="run-timeout" className="text-xs font-medium text-zinc-700">
          Time limit (seconds)
        </Label>
        <Input
          id="run-timeout"
          type="number"
          min={30}
          max={3600}
          value={limits.timeout_seconds}
          onChange={(event) =>
            onChange({
              ...limits,
              timeout_seconds:
                parseBounded(event.target.value, 30, 3600) ?? limits.timeout_seconds,
            })
          }
          className="h-8 text-xs"
        />
        <p className="text-[11px] text-zinc-500">Stops the answer after this time.</p>
      </div>
    </div>
  </div>
);
