"use client";

import React from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { SubagentSettings } from "@/types/agent";

interface SubagentSettingsEditorProps {
  settings: SubagentSettings;
  onChange: (settings: SubagentSettings) => void;
}

/**
 * Clamps a typed number into a range, keeping the previous value for empty input.
 *
 * @param raw - Typed text.
 * @param min - Lowest allowed value.
 * @param max - Highest allowed value.
 * @param fallback - Value kept when the input is not a number.
 * @returns The value to store.
 */
function clampInput(raw: string, min: number, max: number, fallback: number): number {
  const value = Number.parseInt(raw, 10);
  if (Number.isNaN(value)) return fallback;
  return Math.min(Math.max(value, min), max);
}

/** Run limits and expected output of a sub-agent. */
export const SubagentSettingsEditor: React.FC<SubagentSettingsEditorProps> = ({
  settings,
  onChange,
}) => (
  <div className="space-y-4 border-b border-zinc-200 pb-6">
    <div>
      <h2 className="text-sm font-semibold tracking-tight text-zinc-900">Run Limits &amp; Result</h2>
      <p className="mt-0.5 text-xs text-zinc-500">
        A sub-agent stops at these limits and returns what it found. Its result is all the
        delegating agent sees.
      </p>
    </div>

    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="space-y-1">
        <Label htmlFor="subagent-max-steps" className="text-xs font-medium text-zinc-700">
          Maximum steps
        </Label>
        <Input
          id="subagent-max-steps"
          type="number"
          min={1}
          max={25}
          value={settings.max_steps}
          onChange={(event) =>
            onChange({
              ...settings,
              max_steps: clampInput(event.target.value, 1, 25, settings.max_steps),
            })
          }
          className="h-8 text-xs"
        />
        <p className="text-[11px] text-zinc-500">Tool-calling rounds per task (1 to 25).</p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="subagent-timeout" className="text-xs font-medium text-zinc-700">
          Time limit (seconds)
        </Label>
        <Input
          id="subagent-timeout"
          type="number"
          min={10}
          max={600}
          value={settings.timeout_seconds}
          onChange={(event) =>
            onChange({
              ...settings,
              timeout_seconds: clampInput(event.target.value, 10, 600, settings.timeout_seconds),
            })
          }
          className="h-8 text-xs"
        />
        <p className="text-[11px] text-zinc-500">Stops the task after this time (10 to 600).</p>
      </div>
    </div>

    <div className="space-y-1">
      <Label htmlFor="subagent-output" className="text-xs font-medium text-zinc-700">
        Expected result
      </Label>
      <Textarea
        id="subagent-output"
        value={settings.output_format}
        maxLength={2000}
        onChange={(event) => onChange({ ...settings, output_format: event.target.value })}
        placeholder="e.g., A short summary, then a bullet list of findings with their source URL."
        className="min-h-20 text-xs"
      />
    </div>
  </div>
);
