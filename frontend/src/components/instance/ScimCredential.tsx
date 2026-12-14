"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ScimCredentialProps {
  label: string;
  value: string;
  hint?: string;
}

/**
 * Read-only value with a copy button, for the tenant URL and the token.
 *
 * Args:
 *   label (string): Field label.
 *   value (string): Value to show and copy.
 *   hint (string | undefined): Note under the value.
 *
 * Returns:
 *   React.ReactElement: The field.
 */
export const ScimCredential: React.FC<ScimCredentialProps> = ({ label, value, hint }) => {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-1">
      <p className="text-xs font-medium text-zinc-700">{label}</p>
      <div className="flex items-center gap-2">
        <code className="flex-1 min-w-0 truncate rounded-md border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-xs text-zinc-800">
          {value}
        </code>
        <Button type="button" size="sm" variant="outline" onClick={copy} aria-label={`Copy ${label}`}>
          {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
        </Button>
      </div>
      {hint && <p className="text-[11px] text-zinc-500">{hint}</p>}
    </div>
  );
};
