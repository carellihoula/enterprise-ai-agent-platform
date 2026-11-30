"use client";

import React, { useState } from "react";
import { Lock, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export interface HeaderEntry {
  key: string;
  value: string;
}

interface CustomHeadersEditorProps {
  existingHeaderKeys: string[];
  headers: HeaderEntry[];
  onChange: (headers: HeaderEntry[]) => void;
  onClearExisting: () => void;
}

/**
 * Key/value editor for encrypted enterprise API Gateway HTTP headers on Custom providers.
 */
export const CustomHeadersEditor: React.FC<CustomHeadersEditorProps> = ({
  existingHeaderKeys,
  headers,
  onChange,
  onClearExisting,
}) => {
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("");

  const handleAdd = () => {
    const k = newKey.trim();
    const v = newVal.trim();
    if (!k || !v) return;
    onChange([...headers.filter((h) => h.key !== k), { key: k, value: v }]);
    setNewKey("");
    setNewVal("");
  };

  return (
    <div className="space-y-2.5 pb-4 border-b border-zinc-200">
      <div className="flex items-center justify-between gap-2">
        <div>
          <Label className="text-xs font-semibold text-zinc-900 flex items-center gap-1.5">
            <Lock className="w-3.5 h-3.5 text-zinc-500" />
            <span>Gateway Custom Headers (optional, encrypted at rest)</span>
          </Label>
          <p className="text-[11px] text-zinc-500 mt-0.5">
            Add custom HTTP headers required by your enterprise API gateway (e.g., x-api-key, Ocp-Apim-Subscription-Key).
          </p>
        </div>
        {existingHeaderKeys.length > 0 && (
          <button
            type="button"
            onClick={onClearExisting}
            className="text-[11px] text-rose-600 hover:underline cursor-pointer"
          >
            Clear saved headers
          </button>
        )}
      </div>

      {existingHeaderKeys.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {existingHeaderKeys.map((k) => (
            <Badge key={k} variant="secondary" className="text-[11px] font-mono">
              {k}: ••••••
            </Badge>
          ))}
        </div>
      )}

      {headers.length > 0 && (
        <div className="space-y-1.5">
          {headers.map((h) => (
            <div key={h.key} className="flex items-center gap-2 text-xs">
              <span className="font-mono px-2 py-1 rounded bg-zinc-100 text-zinc-800">
                {h.key}
              </span>
              <span className="text-zinc-400">=</span>
              <span className="font-mono text-zinc-600 truncate max-w-xs">
                {"•".repeat(Math.min(h.value.length, 12))}
              </span>
              <button
                type="button"
                onClick={() => onChange(headers.filter((item) => item.key !== h.key))}
                className="p-1 text-zinc-400 hover:text-rose-600 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-2 max-w-xl">
        <Input
          type="text"
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
          placeholder="Header name (e.g., x-api-key)"
          className="h-8 text-xs font-mono flex-1 min-w-[160px]"
        />
        <Input
          type="password"
          value={newVal}
          onChange={(e) => setNewVal(e.target.value)}
          placeholder="Header value"
          className="h-8 text-xs font-mono flex-1 min-w-[160px]"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleAdd}
          className="h-8 text-xs gap-1 cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Add Header</span>
        </Button>
      </div>
    </div>
  );
};
