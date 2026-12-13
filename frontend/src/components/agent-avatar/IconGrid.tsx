import React from "react";
import { DynamicIcon, type IconName } from "lucide-react/dynamic";
import { cn } from "@/lib/utils";

interface IconGridProps {
  icons: readonly IconName[];
  selected: IconName;
  onSelect: (icon: IconName) => void;
  /** Reports the icon under the pointer, so its name can be shown. */
  onHover: (icon: IconName | null) => void;
}

/**
 * Grid of icon buttons; the selected one is highlighted.
 */
export const IconGrid: React.FC<IconGridProps> = ({ icons, selected, onSelect, onHover }) => (
  <div className="grid grid-cols-8 gap-1" onMouseLeave={() => onHover(null)}>
    {icons.map((icon) => (
      <button
        key={icon}
        type="button"
        aria-label={icon}
        aria-pressed={icon === selected}
        onClick={() => onSelect(icon)}
        onMouseEnter={() => onHover(icon)}
        onFocus={() => onHover(icon)}
        className={cn(
          "flex h-9 w-9 items-center justify-center rounded-md text-zinc-600 transition-colors cursor-pointer",
          icon === selected ? "bg-zinc-900 text-white" : "hover:bg-zinc-100 hover:text-zinc-900",
        )}
      >
        <DynamicIcon name={icon} className="h-4 w-4" fallback={() => <span className="h-4 w-4 rounded bg-zinc-100" />} />
      </button>
    ))}
  </div>
);
