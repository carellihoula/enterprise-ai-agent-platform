"use client";

import React, { memo } from "react";
import { Bot } from "lucide-react";
import { DynamicIcon } from "lucide-react/dynamic";
import { cn } from "@/lib/utils";
import { AVATAR_COLORS, parseAvatar } from "./avatar";

const SIZES = {
  sm: { tile: "h-8 w-8 rounded-md", icon: "h-4 w-4" },
  md: { tile: "h-10 w-10 rounded-lg", icon: "h-[18px] w-[18px]" },
  lg: { tile: "h-14 w-14 rounded-xl", icon: "h-6 w-6" },
} as const;

interface AgentAvatarProps {
  /** Stored avatar value (`icon` or `icon:color`). */
  avatar?: string | null;
  size?: keyof typeof SIZES;
  className?: string;
}

/**
 * The colored icon tile that identifies an agent across the app.
 */
const BaseAgentAvatar: React.FC<AgentAvatarProps> = ({ avatar, size = "md", className }) => {
  const { icon, color } = parseAvatar(avatar);
  const dims = SIZES[size];
  return (
    <div
      className={cn(
        "flex shrink-0 items-center justify-center border",
        dims.tile,
        AVATAR_COLORS[color].tile,
        className,
      )}
    >
      {/* [Lazy Icons] Each icon is fetched on first use; the bot keeps the tile filled meanwhile */}
      <DynamicIcon name={icon} className={dims.icon} fallback={() => <Bot className={dims.icon} />} />
    </div>
  );
};

export const AgentAvatar = memo(BaseAgentAvatar);
