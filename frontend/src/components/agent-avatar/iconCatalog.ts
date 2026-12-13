/**
 * Curated icon groups shown before the user searches the whole Lucide set.
 */

import type { IconName } from "lucide-react/dynamic";

export interface IconCategory {
  id: string;
  label: string;
  icons: IconName[];
}

export const ICON_CATEGORIES: IconCategory[] = [
  {
    id: "assistants",
    label: "Assistants",
    icons: ["bot", "bot-message-square", "sparkles", "wand-sparkles", "brain", "brain-circuit", "cpu", "zap", "lightbulb", "rocket", "atom", "orbit", "ghost", "smile", "crown", "star"],
  },
  {
    id: "engineering",
    label: "Engineering",
    icons: ["code-xml", "terminal", "braces", "git-branch", "git-pull-request", "bug", "database", "server", "cloud", "container", "workflow", "blocks", "puzzle", "wrench", "cog", "shield-check"],
  },
  {
    id: "data",
    label: "Data & research",
    icons: ["chart-line", "chart-pie", "chart-column", "table", "sheet", "search", "telescope", "microscope", "flask-conical", "library", "book-open", "graduation-cap", "file-search", "scan-search", "sigma", "calculator"],
  },
  {
    id: "business",
    label: "Business",
    icons: ["briefcase", "building-2", "landmark", "scale", "handshake", "badge-dollar-sign", "wallet", "credit-card", "receipt", "shopping-cart", "package", "truck", "target", "trending-up", "megaphone", "presentation"],
  },
  {
    id: "people",
    label: "People & support",
    icons: ["users", "user-round", "headset", "life-buoy", "heart-handshake", "message-circle", "messages-square", "mail", "phone", "calendar", "clipboard-list", "list-checks", "notebook-pen", "pen-line", "languages", "globe"],
  },
  {
    id: "creative",
    label: "Creative",
    icons: ["palette", "brush", "pen-tool", "image", "camera", "film", "music", "mic", "feather", "layers", "shapes", "sparkle", "flame", "leaf", "mountain", "compass"],
  },
];
