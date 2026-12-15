"use client";

import React from "react";
import { LayoutGrid, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";

interface CanvasToolbarProps {
  /** Name of the selected node new steps are added after; null adds a free step. */
  afterLabel: string | null;
  onAddStep: () => void;
  onTidy: () => void;
}

/**
 * Floating actions of the canvas: add a step, arrange the nodes, and how linking works.
 */
export const CanvasToolbar: React.FC<CanvasToolbarProps> = ({ afterLabel, onAddStep, onTidy }) => (
  <div className="flex flex-col items-start gap-1.5">
    <div className="flex items-center gap-1 rounded-xl border border-zinc-200 bg-white p-1 shadow-sm">
      <Button size="sm" className="h-7 text-xs" onClick={onAddStep}>
        <Plus className="h-3.5 w-3.5" />
        {afterLabel ? `Add step after ${afterLabel}` : "Add agent step"}
      </Button>
      <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={onTidy} title="Arrange the nodes in rows">
        <LayoutGrid className="h-3.5 w-3.5" />
        Tidy up
      </Button>
    </div>
    <p className="rounded-md bg-white/80 px-1.5 py-0.5 text-[10px] text-zinc-400 backdrop-blur">
      Drag from a node&apos;s bottom dot to another node to link them. Several links run in parallel.
    </p>
  </div>
);
