/**
 * Encoding of the vision choice of a knowledge base as one select value.
 */

import type { KnowledgeBase, VisionOption } from "@/types/knowledge";

/** Visual pages are indexed as text only. */
export const VISION_NONE = "none";
/** The agent's own chat model describes visual pages. */
export const VISION_SAME_AS_CHAT = "chat";

export interface VisionSettings {
  vision_enabled: boolean;
  vision_provider_config_id: string | null;
  vision_model: string | null;
}

/**
 * Select value of the vision settings stored on a knowledge base.
 */
export function visionValueOf(
  base: Pick<KnowledgeBase, "vision_enabled" | "vision_provider_config_id" | "vision_model">,
): string {
  if (!base.vision_enabled) return VISION_NONE;
  if (!base.vision_model) return VISION_SAME_AS_CHAT;
  return `${base.vision_provider_config_id ?? ""}::${base.vision_model}`;
}

/**
 * Vision settings to save for a select value.
 */
export function visionSettingsFor(value: string, options: VisionOption[]): VisionSettings {
  if (value === VISION_NONE) {
    return { vision_enabled: false, vision_provider_config_id: null, vision_model: null };
  }
  const option = options.find((item) => item.value === value);
  if (!option) {
    return { vision_enabled: true, vision_provider_config_id: null, vision_model: null };
  }
  return { vision_enabled: true, vision_provider_config_id: option.configId, vision_model: option.model };
}
