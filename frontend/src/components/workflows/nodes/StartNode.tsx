"use client";

import React, { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Play } from "lucide-react";
import type { FlowNode } from "../graph";
import { TerminalNode } from "./TerminalNode";

/**
 * Entry of the chain: the text typed when the workflow is run.
 */
export const StartNode = memo(function StartNode({ selected }: NodeProps<FlowNode>) {
  return (
    <TerminalNode
      icon={<Play className="ml-0.5 h-4 w-4 fill-current" />}
      iconClassName="bg-gradient-to-br from-zinc-700 to-zinc-900"
      kicker="Trigger"
      title="Manual run"
      hint="Starts from the text you enter"
      selected={selected}
    >
      <Handle type="source" position={Position.Bottom} />
    </TerminalNode>
  );
});
