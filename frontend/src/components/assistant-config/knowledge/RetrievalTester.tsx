import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { searchKnowledgeBase } from "@/lib/knowledgeApi";
import type { KnowledgeSearchHit } from "@/types/knowledge";

const CHUNK_TYPE_LABELS: Record<string, string> = {
  visual_description: "visual description",
  table_schema: "table schema",
  table_rows: "table rows",
};

interface RetrievalTesterProps {
  kbId: string;
  disabled: boolean;
}

/**
 * Formats where a passage comes from (file, page range or sheet).
 */
function describeSource(hit: KnowledgeSearchHit): string {
  if (hit.page_number !== null) {
    const pages =
      hit.page_end && hit.page_end !== hit.page_number
        ? `pages ${hit.page_number}-${hit.page_end}`
        : `page ${hit.page_number}`;
    return `${hit.filename}, ${pages}`;
  }
  return hit.sheet ? `${hit.filename}, sheet ${hit.sheet}` : hit.filename;
}

/**
 * Runs the same search an agent would and shows the ranked passages with their scores.
 */
export const RetrievalTester: React.FC<RetrievalTesterProps> = ({ kbId, disabled }) => {
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: (text: string) => searchKnowledgeBase(kbId, text) });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (query.trim()) search.mutate(query.trim());
  };

  return (
    <div className="space-y-3">
      <form onSubmit={submit} className="flex gap-2">
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={disabled ? "Index a document first" : "Ask a question to see what the agent would retrieve"}
          disabled={disabled}
          className="h-8 text-xs"
        />
        <Button
          type="submit"
          size="sm"
          disabled={disabled || !query.trim() || search.isPending}
          className="h-8 gap-1.5 bg-zinc-900 px-3 text-xs text-white hover:bg-zinc-800"
        >
          {search.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
          Test
        </Button>
      </form>

      {search.error && <p className="text-[11px] text-red-600">{search.error.message}</p>}
      {search.data && search.data.length === 0 && (
        <p className="text-[11px] text-zinc-500">No passage matched this question.</p>
      )}
      {search.data && search.data.length > 0 && (
        <ol className="space-y-2">
          {search.data.map((hit, index) => (
            <li key={`${hit.document_id}-${index}`} className="rounded-md border border-zinc-200 p-3">
              <div className="mb-1.5 flex items-center justify-between gap-2 text-[11px]">
                <span className="flex min-w-0 items-center gap-1.5">
                  <span className="truncate font-medium text-zinc-800">
                    {index + 1}. {describeSource(hit)}
                  </span>
                  {CHUNK_TYPE_LABELS[hit.chunk_type] && (
                    <span className="shrink-0 rounded bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700">
                      {CHUNK_TYPE_LABELS[hit.chunk_type]}
                    </span>
                  )}
                </span>
                <span className="shrink-0 font-mono text-zinc-500">{hit.score.toFixed(2)}</span>
              </div>
              <p className="line-clamp-6 whitespace-pre-wrap text-[11px] leading-relaxed text-zinc-600">
                {hit.content}
              </p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
};
