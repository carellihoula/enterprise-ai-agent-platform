import React, { useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface ListFieldProps {
  label: string;
  hint?: string;
  values: string[];
  onChange: (values: string[]) => void;
  placeholder?: string;
}

const split = (text: string): string[] =>
  text
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

/**
 * Edits a short list of values typed as comma-separated text.
 */
export const ListField: React.FC<ListFieldProps> = ({ label, hint, values, onChange, placeholder }) => {
  // [Typing] Keep the raw text so a trailing comma or space is not erased while typing
  const [text, setText] = useState(values.join(", "));
  return (
    <div className="space-y-1">
      <Label className="text-xs font-medium text-zinc-700">{label}</Label>
      <Input
        value={text}
        placeholder={placeholder}
        className="h-8 text-xs"
        onChange={(e) => {
          setText(e.target.value);
          onChange(split(e.target.value));
        }}
      />
      {hint && <p className="text-xs text-zinc-400">{hint}</p>}
    </div>
  );
};
