import React from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { AVATAR_COLORS, type AvatarColor } from "./avatar";

interface ColorSwatchesProps {
  value: AvatarColor;
  onChange: (color: AvatarColor) => void;
}

/**
 * Row of color dots for the avatar tile.
 */
export const ColorSwatches: React.FC<ColorSwatchesProps> = ({ value, onChange }) => (
  <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Avatar color">
    {(Object.keys(AVATAR_COLORS) as AvatarColor[]).map((color) => (
      <button
        key={color}
        type="button"
        role="radio"
        aria-checked={value === color}
        aria-label={color}
        onClick={() => onChange(color)}
        className={cn(
          "flex h-5 w-5 items-center justify-center rounded-full ring-offset-2 transition-transform hover:scale-110 cursor-pointer",
          AVATAR_COLORS[color].swatch,
          value === color && "ring-2 ring-zinc-900",
        )}
      >
        {value === color && <Check className="h-3 w-3 text-white" />}
      </button>
    ))}
  </div>
);
