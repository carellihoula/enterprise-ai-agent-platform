import React from "react";
import { ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";

interface BackButtonProps {
  label: string;
  onClick: () => void;
}

/**
 * Return action of the evaluation pages, styled like "Back to Agents" in the agent editor.
 */
export const BackButton: React.FC<BackButtonProps> = ({ label, onClick }) => (
  <Button
    variant="outline"
    size="sm"
    onClick={onClick}
    className="text-xs rounded-md border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-900 gap-1.5 shadow-none shrink-0"
  >
    <ArrowLeft className="w-3.5 h-3.5 text-zinc-400" />
    <span>{label}</span>
  </Button>
);
