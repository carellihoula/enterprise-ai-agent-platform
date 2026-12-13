/**
 * Agent avatar format: a Lucide icon name and a color, stored as `icon` or `icon:color`
 * (e.g. `rocket:violet`). Values saved before colors existed (`bot`, `code`...) still work.
 */

import { iconNames, type IconName } from "lucide-react/dynamic";

export type AvatarColor =
  | "zinc"
  | "red"
  | "orange"
  | "amber"
  | "lime"
  | "emerald"
  | "teal"
  | "sky"
  | "blue"
  | "indigo"
  | "violet"
  | "fuchsia"
  | "rose";

/** Tile classes per color; listed literally so Tailwind keeps them in the build. */
export const AVATAR_COLORS: Record<AvatarColor, { tile: string; swatch: string }> = {
  zinc: { tile: "bg-zinc-100 text-zinc-700 border-zinc-200", swatch: "bg-zinc-500" },
  red: { tile: "bg-red-50 text-red-600 border-red-100", swatch: "bg-red-500" },
  orange: { tile: "bg-orange-50 text-orange-600 border-orange-100", swatch: "bg-orange-500" },
  amber: { tile: "bg-amber-50 text-amber-600 border-amber-100", swatch: "bg-amber-500" },
  lime: { tile: "bg-lime-50 text-lime-700 border-lime-100", swatch: "bg-lime-500" },
  emerald: { tile: "bg-emerald-50 text-emerald-600 border-emerald-100", swatch: "bg-emerald-500" },
  teal: { tile: "bg-teal-50 text-teal-600 border-teal-100", swatch: "bg-teal-500" },
  sky: { tile: "bg-sky-50 text-sky-600 border-sky-100", swatch: "bg-sky-500" },
  blue: { tile: "bg-blue-50 text-blue-600 border-blue-100", swatch: "bg-blue-500" },
  indigo: { tile: "bg-indigo-50 text-indigo-600 border-indigo-100", swatch: "bg-indigo-500" },
  violet: { tile: "bg-violet-50 text-violet-600 border-violet-100", swatch: "bg-violet-500" },
  fuchsia: { tile: "bg-fuchsia-50 text-fuchsia-600 border-fuchsia-100", swatch: "bg-fuchsia-500" },
  rose: { tile: "bg-rose-50 text-rose-600 border-rose-100", swatch: "bg-rose-500" },
};

export const DEFAULT_ICON: IconName = "bot";
export const DEFAULT_COLOR: AvatarColor = "zinc";

const KNOWN_ICONS = new Set<string>(iconNames);
// [Legacy] Identifiers used before the picker that are not Lucide names
const LEGACY_ICONS: Record<string, IconName> = { code2: "code-xml" };

export interface ParsedAvatar {
  icon: IconName;
  color: AvatarColor;
}

/** Reads a stored avatar, falling back to the default icon and color. */
export function parseAvatar(value?: string | null): ParsedAvatar {
  const [rawIcon = "", rawColor = ""] = (value ?? "").toLowerCase().split(":");
  const icon = LEGACY_ICONS[rawIcon] ?? (KNOWN_ICONS.has(rawIcon) ? (rawIcon as IconName) : DEFAULT_ICON);
  const color = rawColor in AVATAR_COLORS ? (rawColor as AvatarColor) : DEFAULT_COLOR;
  return { icon, color };
}

/** Builds the stored value; the default color is omitted to keep old values unchanged. */
export function formatAvatar({ icon, color }: ParsedAvatar): string {
  return color === DEFAULT_COLOR ? icon : `${icon}:${color}`;
}

/** Every Lucide icon name, for the search in the picker. */
export const ALL_ICON_NAMES: readonly IconName[] = iconNames;
