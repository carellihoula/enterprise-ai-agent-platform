"use client";

import React, { useState } from "react";
import { Check, ChevronsUpDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

/** Option of a searchable select: only `label` is displayed, `keywords` are searched. */
export interface ComboboxOption {
  id: string;
  label: string;
  keywords: string[];
}

interface ComboboxProps {
  options: ComboboxOption[];
  value: string | null;
  onChange: (id: string) => void;
  placeholder: string;
  searchPlaceholder: string;
  emptyText: string;
  /** Overrides the trigger width, e.g. to fill a form column. */
  triggerClassName?: string;
  disabled?: boolean;
}

/**
 * shadcn/ui combobox: a searchable single-select built on Popover and Command.
 */
export const Combobox: React.FC<ComboboxProps> = ({
  options,
  value,
  onChange,
  placeholder,
  searchPlaceholder,
  emptyText,
  triggerClassName,
  disabled = false,
}) => {
  const [open, setOpen] = useState(false);
  const selected = options.find((o) => o.id === value);

  return (
    // [Focus] Modal so the search input keeps focus even inside a dialog's focus trap
    <Popover open={open} onOpenChange={setOpen} modal>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          role="combobox"
          aria-expanded={open}
          disabled={disabled}
          className={cn("w-full sm:w-64 justify-between font-normal", triggerClassName)}
        >
          <span className={cn("truncate", !selected && "text-zinc-400")}>
            {selected?.label ?? placeholder}
          </span>
          <ChevronsUpDown className="w-3.5 h-3.5 shrink-0 text-zinc-400" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[var(--radix-popover-trigger-width)] min-w-64">
        {/* [Search] Match on keywords (name and email) rather than on the opaque id value */}
        <Command
          filter={(_value, search, keywords) =>
            (keywords ?? []).join(" ").toLowerCase().includes(search.trim().toLowerCase()) ? 1 : 0
          }
        >
          <CommandInput placeholder={searchPlaceholder} />
          <CommandList>
            <CommandEmpty>{emptyText}</CommandEmpty>
            {options.map((option) => (
              <CommandItem
                key={option.id}
                value={option.id}
                keywords={option.keywords}
                onSelect={(id) => {
                  onChange(id);
                  setOpen(false);
                }}
              >
                <Check
                  className={cn(
                    "w-3.5 h-3.5 shrink-0",
                    option.id === value ? "opacity-100" : "opacity-0",
                  )}
                />
                <span className="truncate">{option.label}</span>
              </CommandItem>
            ))}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
};
