import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useVisionCheck } from "@/hooks/useKnowledgeSettings";
import type { VisionOption } from "@/types/knowledge";
import { VISION_NONE, VISION_SAME_AS_CHAT, visionSettingsFor } from "./visionChoice";

interface VisionModelSelectProps {
  agentId: string;
  value: string;
  options: VisionOption[];
  disabled?: boolean;
  /** Set when the stored model's provider was removed from Models. */
  missingProvider?: boolean;
  onChange: (value: string) => void;
}

/**
 * Result of the image test of the model the builder just picked. A failed test only warns:
 * the builder may keep the model.
 */
const VisionCheckHint: React.FC<{ agentId: string; value: string; options: VisionOption[] }> = ({
  agentId,
  value,
  options,
}) => {
  const settings = visionSettingsFor(value, options);
  const check = useVisionCheck(agentId, {
    value,
    configId: settings.vision_provider_config_id,
    model: settings.vision_model,
  });

  if (check.isLoading) {
    return (
      <p className="flex items-center gap-1 text-[11px] text-zinc-500">
        <Loader2 className="h-3 w-3 animate-spin" />
        Testing that the model reads images...
      </p>
    );
  }
  if (check.error) {
    return <p className="text-[11px] text-zinc-500">{check.error.message}</p>;
  }
  if (check.data?.reads_images) {
    return (
      <p className="flex items-center gap-1 text-[11px] text-emerald-700">
        <CheckCircle2 className="h-3 w-3" />
        {check.data.model} reads images.
      </p>
    );
  }
  return (
    <p className="flex items-start gap-1 text-[11px] leading-relaxed text-amber-700">
      <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
      <span>
        {check.data?.message ?? "This model could not read a test image."} Charts and scanned pages
        may stay undescribed; pick a multimodal model.
      </span>
    </p>
  );
};

/**
 * Vision model of an agent's knowledge base: none, the agent's chat model, or any chat model
 * configured in Models. Picking one runs a quick image test.
 */
export const VisionModelSelect: React.FC<VisionModelSelectProps> = ({
  agentId,
  value,
  options,
  disabled,
  missingProvider,
  onChange,
}) => {
  // [Cost] Only a model the builder just picked is tested, never the stored one on page load
  const [tested, setTested] = useState<string | null>(null);
  // [Stale Choice] A stored model no longer listed in Models still shows its name
  const orphanModel =
    value.includes("::") && !options.some((option) => option.value === value)
      ? value.split("::")[1]
      : null;

  const choose = (next: string) => {
    setTested(next === VISION_NONE ? null : next);
    onChange(next);
  };

  return (
    <div className="space-y-1.5">
      <Label className="text-xs text-zinc-700">Vision model</Label>
      <Select value={value} onValueChange={choose} disabled={disabled}>
        <SelectTrigger className="h-8 text-xs [&>span]:truncate">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={VISION_SAME_AS_CHAT}>Same as chat model</SelectItem>
          <SelectItem value={VISION_NONE}>None (text only)</SelectItem>
          {(options.length > 0 || orphanModel) && <SelectSeparator />}
          {orphanModel && <SelectItem value={value}>{orphanModel}</SelectItem>}
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <p className="text-[11px] text-zinc-500">
        PDF files only: describes charts, diagrams and scanned pages so the agent can search them.
        Choose a model that reads images.
      </p>
      {missingProvider && (
        <p className="text-[11px] text-red-600">
          Its provider was removed from Models: pick another vision model.
        </p>
      )}
      {tested === value && <VisionCheckHint agentId={agentId} value={value} options={options} />}
    </div>
  );
};
