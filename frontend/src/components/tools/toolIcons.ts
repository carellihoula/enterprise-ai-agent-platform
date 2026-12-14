/**
 * Icons of the built-in tools, shared by the catalog cards and the detail page.
 */

import React from "react";
import { Braces, Calculator, Clock, FileSpreadsheet, FileText, Globe, Search, Sheet, Wrench } from "lucide-react";

const TOOL_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  get_current_datetime: Clock,
  calculator: Calculator,
  fetch_webpage: Globe,
  parse_csv_excel: FileSpreadsheet,
  analyze_spreadsheet: Sheet,
  extract_pdf_text: FileText,
  json_query: Braces,
  web_search: Search,
};

/** Draws the icon of a tool, or a generic wrench for tools without one. */
export function ToolIcon({ name, className }: { name: string; className?: string }) {
  return React.createElement(TOOL_ICONS[name] ?? Wrench, { className });
}
