import React from "react";
import { ProviderBrandIcon } from "@/components/assistant-config/ProviderBrandIcon";

const PROVIDERS: { id: string; label: string }[] = [
  { id: "openai", label: "OpenAI" },
  { id: "anthropic", label: "Anthropic" },
  { id: "gemini", label: "Gemini" },
  { id: "mistral", label: "Mistral" },
  { id: "groq", label: "Groq" },
  { id: "openrouter", label: "OpenRouter" },
  { id: "custom", label: "your endpoint" },
];

/**
 * Supported model providers, shown in monochrome with the in-app brand icons.
 */
export const ProviderStrip: React.FC = () => (
  <section aria-label="Supported model providers" className="border-t border-(--lp-border)">
    <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-8 sm:px-6 md:flex-row md:items-center">
      <p className="shrink-0 font-mono text-[11px] uppercase tracking-[0.16em] text-(--lp-subtle)">
        Runs on
      </p>
      <ul className="flex flex-wrap items-center gap-x-8 gap-y-4">
        {PROVIDERS.map((provider) => (
          <li
            key={provider.id}
            className="flex items-center gap-2 text-sm text-(--lp-muted) grayscale transition hover:text-(--lp-fg) hover:grayscale-0"
          >
            <ProviderBrandIcon providerId={provider.id} className="h-4 w-4" />
            {provider.label}
          </li>
        ))}
      </ul>
    </div>
  </section>
);
