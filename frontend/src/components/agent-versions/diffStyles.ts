/**
 * GitHub diff colors shared by the compare view: line backgrounds, gutters and markers.
 */

import type { DiffLineKind } from "./versionDiff";

/** Background of the code cell for each kind of line. */
export const LINE_BG: Record<DiffLineKind, string> = {
  same: "bg-white",
  added: "bg-[#e6ffec]",
  removed: "bg-[#ffebe9]",
};

/** Background of the line-number gutter, a shade darker than the line. */
export const GUTTER_BG: Record<DiffLineKind, string> = {
  same: "bg-white",
  added: "bg-[#ccffd8]",
  removed: "bg-[#ffd7d5]",
};

export const MARKERS: Record<DiffLineKind, string> = { same: " ", added: "+", removed: "-" };

/** Border and header colors of a diff file box. */
export const FILE_BORDER = "border-[#d0d7de]";
export const FILE_HEADER_BG = "bg-[#f6f8fa]";
