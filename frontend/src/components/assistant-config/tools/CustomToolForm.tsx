"use client";

import React, { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

const CUSTOM_TOOL_TYPES = [
  { value: "api", label: "REST API (HTTP Webhook)" },
  { value: "rag", label: "RAG / Documents" },
  { value: "database", label: "Database (SQL)" },
  { value: "custom", label: "Custom Script" },
];

interface CustomToolFormProps {
  onAdd: (tool: { name: string; type: string; description?: string }) => void;
  onCancel: () => void;
}

/** Inline form declaring a custom tool on the agent. */
export const CustomToolForm: React.FC<CustomToolFormProps> = ({ onAdd, onCancel }) => {
  const [name, setName] = useState("");
  const [type, setType] = useState("api");
  const [description, setDescription] = useState("");

  const submit = () => {
    if (!name.trim()) return;
    onAdd({ name: name.trim(), type, description: description.trim() || undefined });
  };

  return (
    <div className="space-y-2.5 rounded-lg border border-zinc-200 bg-zinc-50 p-3">
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <Input
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Custom tool name"
          className="h-8 bg-white text-xs"
        />
        <Select value={type} onValueChange={setType}>
          <SelectTrigger className="h-8 bg-white text-xs" aria-label="Custom tool type">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {CUSTOM_TOOL_TYPES.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Input
        value={description}
        onChange={(event) => setDescription(event.target.value)}
        placeholder="Tool description"
        className="h-8 bg-white text-xs"
      />
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="button" size="sm" onClick={submit}>
          Add
        </Button>
      </div>
    </div>
  );
};
