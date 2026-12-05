import React, { useState } from "react";
import { Layers, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { EmbeddingModelEntry } from "@/types/agent";

interface EmbeddingModelsManagerProps {
  providerId: string;
  providerName: string;
  names: string[];
  saved: EmbeddingModelEntry[];
  onChange: (names: string[]) => void;
}

/** Providers whose API offers embedding models. */
export const EMBEDDING_PROVIDER_IDS = new Set([
  "gemini",
  "google",
  "openai",
  "mistral",
  "mistralai",
  "custom",
]);

/** Embedding models pre-filled in the list of a provider that is not configured yet. */
export const DEFAULT_EMBEDDING_MODELS: Record<string, string[]> = {
  gemini: ["gemini-embedding-2", "gemini-embedding-001"],
  openai: ["text-embedding-3-small", "text-embedding-3-large"],
};

/** Suggested embedding models; any other name can be typed. */
const SUGGESTIONS: Record<string, string[]> = {
  gemini: ["gemini-embedding-2", "gemini-embedding-001"],
  openai: ["text-embedding-3-small", "text-embedding-3-large"],
  mistral: ["mistral-embed"],
  custom: ["bge-m3", "nomic-embed-text", "mxbai-embed-large"],
};

/**
 * Embedding models of a provider, edited like its chat models and saved with "Save Provider".
 * They are kept apart from chat models so agents never pick one as a chat model; new ones are
 * tested on save, which also measures their vector size.
 */
export const EmbeddingModelsManager: React.FC<EmbeddingModelsManagerProps> = ({
  providerId,
  providerName,
  names,
  saved,
  onChange,
}) => {
  const [input, setInput] = useState("");

  if (!EMBEDDING_PROVIDER_IDS.has(providerId)) {
    return (
      <p className="border-b border-zinc-200 pb-6 text-[11px] text-zinc-500">
        {providerName} has no embedding models. Add another provider (OpenAI, Gemini, Mistral or a
        custom endpoint) to index agent files.
      </p>
    );
  }

  const add = (event: React.FormEvent) => {
    event.preventDefault();
    const name = input.trim();
    if (name && !names.includes(name)) onChange([...names, name]);
    setInput("");
  };

  return (
    <div className="space-y-4 border-b border-zinc-200 pb-6">
      <div>
        <Label className="flex items-center gap-1.5 text-xs font-semibold tracking-tight text-zinc-900">
          <Layers className="h-3.5 w-3.5" />
          Embedding models for {providerName} ({names.length})
        </Label>
        <p className="mt-0.5 text-[11px] text-zinc-500">
          Used to index the files of agents (RAG), with this provider&apos;s key. They are not offered as
          chat models. New models are tested when you save the provider.
        </p>
      </div>

      <form onSubmit={add} className="flex items-center gap-2">
        <input
          type="text"
          list={`embedding-suggestions-${providerId}`}
          placeholder="Type an embedding model ID (e.g. text-embedding-3-small)..."
          value={input}
          onChange={(event) => setInput(event.target.value)}
          className="flex-1 rounded-md border border-zinc-300 bg-white px-3 py-1.5 font-mono text-xs transition-colors focus:border-zinc-900 focus:outline-none focus:ring-1 focus:ring-zinc-900"
        />
        <datalist id={`embedding-suggestions-${providerId}`}>
          {(SUGGESTIONS[providerId] ?? []).map((suggestion) => (
            <option key={suggestion} value={suggestion} />
          ))}
        </datalist>
        <Button
          type="submit"
          size="sm"
          className="shrink-0 gap-1.5 bg-zinc-900 px-3 py-1.5 text-xs text-white shadow-none hover:bg-zinc-800"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Model
        </Button>
      </form>

      <div className="flex flex-wrap items-center gap-2">
        {names.length === 0 ? (
          <div className="w-full rounded-md border border-dashed border-zinc-300 bg-zinc-50/50 px-3 py-4 text-center font-mono text-xs text-zinc-500">
            No embedding model for this provider. Type a model ID above to add one.
          </div>
        ) : (
          names.map((name) => {
            const dimension = saved.find((entry) => entry.name === name)?.dimension;
            return (
              <div
                key={name}
                className="flex items-center gap-2 rounded-md border border-zinc-200 bg-white px-2.5 py-1 font-mono text-xs text-zinc-700"
              >
                <span className="font-medium">{name}</span>
                <span className="text-[10px] text-zinc-400">{dimension ? `${dimension}d` : "new"}</span>
                <button
                  type="button"
                  onClick={() => onChange(names.filter((item) => item !== name))}
                  title={`Remove ${name}`}
                  className="rounded p-0.5 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-rose-600 cursor-pointer"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
