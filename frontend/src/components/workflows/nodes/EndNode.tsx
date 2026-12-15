"use client";

import React, { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Flag } from "lucide-react";
import type { FlowNode } from "../graph";
import { TerminalNode } from "./TerminalNode";

/**
 * Exit of the chain: the last step's answer is the workflow's result.
 */
export const EndNode = memo(function EndNode({ selected }: NodeProps<FlowNode>) {
  return (
    <TerminalNode
      icon={<Flag className="h-4 w-4" />}
      iconClassName="bg-gradient-to-br from-emerald-500 to-emerald-700"
      kicker="Output"
      title="Result"
      hint="Answers of the steps linked into it"
      selected={selected}
    >
      <Handle type="target" position={Position.Top} />
    </TerminalNode>
  );
});
