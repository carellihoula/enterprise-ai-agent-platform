/**
 * Presets of the observability tools traces can be copied to. A preset only decides the
 * suggested address and how credentials become headers; every tool receives OpenTelemetry.
 */

import type { ExportTool } from "@/types/instance";

export interface ExportToolPreset {
  label: string;
  /** Address suggested when the tool is picked. */
  defaultEndpoint: string;
  endpointHint: string;
}

export const EXPORT_TOOLS: Record<ExportTool, ExportToolPreset> = {
  langfuse: {
    label: "Langfuse",
    defaultEndpoint: "https://cloud.langfuse.com/api/public/otel",
    endpointHint:
      "Langfuse Cloud: https://cloud.langfuse.com/api/public/otel (EU) or https://us.cloud.langfuse.com/api/public/otel (US). Self-hosted: your Langfuse address followed by /api/public/otel.",
  },
  phoenix: {
    label: "Arize Phoenix",
    defaultEndpoint: "http://phoenix:6006",
    endpointHint: "Your Phoenix address, as the backend server reaches it (port 6006 by default).",
  },
  otlp: {
    label: "Other (OpenTelemetry)",
    defaultEndpoint: "http://otel-collector:4318",
    endpointHint:
      "OTLP/HTTP receiver of your collector or vendor (Grafana Tempo, Jaeger, Datadog, Honeycomb...), usually on port 4318.",
  },
};

/**
 * Tells whether an address is empty or one of the suggested ones, so it can follow the tool.
 *
 * Args:
 *   endpoint (string): Current address in the form.
 *
 * Returns:
 *   boolean: True when switching tools may replace it.
 */
export const isSuggestedEndpoint = (endpoint: string): boolean =>
  !endpoint.trim() || Object.values(EXPORT_TOOLS).some((t) => t.defaultEndpoint === endpoint.trim());
