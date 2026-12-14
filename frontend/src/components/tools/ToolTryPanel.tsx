import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Loader2, Play } from "lucide-react";
import { testBuiltinTool, type BuiltinToolDescriptor } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ToolFileUpload } from "./ToolFileUpload";

interface ToolTryPanelProps {
  tool: BuiltinToolDescriptor;
}

/**
 * Runs a tool once with hand-written JSON arguments, prefilled with its example.
 */
export const ToolTryPanel: React.FC<ToolTryPanelProps> = ({ tool }) => {
  const [argsInput, setArgsInput] = useState(() => JSON.stringify(tool.sample_args ?? {}, null, 2));
  const [parseError, setParseError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const properties = (tool.parameters_schema.properties ?? {}) as Record<string, unknown>;
  const takesFile = "attachment_id" in properties;

  // [Input Priority] Inline content wins over the attachment in the tools, so drop it on upload
  const applyFile = (attachmentId: string, name: string) => {
    let current: Record<string, unknown> = {};
    try {
      current = JSON.parse(argsInput) as Record<string, unknown>;
    } catch {
      current = {};
    }
    const rest = Object.fromEntries(
      Object.entries(current).filter(([key]) => key !== "csv_text" && key !== "content_base64"),
    );
    setArgsInput(JSON.stringify({ ...rest, attachment_id: attachmentId }, null, 2));
    setFileName(name);
    run.reset();
  };
  const run = useMutation({ mutationFn: (args: Record<string, unknown>) => testBuiltinTool(tool.name, args) });

  const execute = () => {
    try {
      const args = JSON.parse(argsInput) as Record<string, unknown>;
      setParseError(null);
      run.mutate(args);
    } catch {
      setParseError("The arguments are not valid JSON.");
    }
  };
  const result = run.data;

  return (
    <div className="space-y-3 rounded-xl border border-zinc-200 bg-white p-4">
      {takesFile && <ToolFileUpload toolName={tool.name} fileName={fileName} onUploaded={applyFile} />}
      <label htmlFor="tool-args" className="text-xs font-medium text-zinc-700">Arguments (JSON)</label>
      <textarea
        id="tool-args"
        value={argsInput}
        onChange={(e) => setArgsInput(e.target.value)}
        rows={6}
        spellCheck={false}
        className="w-full rounded-md border border-input bg-background px-3 py-2 font-mono text-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
      />
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-rose-600">{parseError ?? run.error?.message}</p>
        <Button size="sm" className="gap-1.5 text-xs" onClick={execute} disabled={run.isPending}>
          {run.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
          Run
        </Button>
      </div>
      {result && (
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <Badge variant={result.ok ? "default" : "destructive"}>{result.ok ? "Success" : "Error"}</Badge>
            <span className="font-mono text-zinc-500">{result.latency_ms.toFixed(0)} ms</span>
          </div>
          <pre className="max-h-72 overflow-auto rounded-md border bg-zinc-50 p-3 font-mono text-xs">
            {JSON.stringify(result.ok ? result.result : { error: result.error }, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};
