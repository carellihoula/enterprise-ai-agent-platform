import React, { useState } from "react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AgentTrace } from "@/components/chat";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import { cn } from "@/lib/utils";
import { AttemptMetrics } from "./AttemptMetrics";
import { ScoreList } from "./ScoreList";
import type { CaseRow } from "./runCases";

interface CaseResultDialogProps {
  row: CaseRow;
  onClose: () => void;
}

/**
 * Everything about one case in a run: each attempt's verdicts, answer and trajectory.
 */
export const CaseResultDialog: React.FC<CaseResultDialogProps> = ({ row, onClose }) => {
  const [index, setIndex] = useState(0);
  const attempt = row.attempts[index];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-sm line-clamp-2">{row.item.input}</DialogTitle>
          <DialogDescription className="text-xs">
            {row.attempts.length} attempt{row.attempts.length === 1 ? "" : "s"}
            {row.item.expected_output ? " · has an expected answer" : ""}
          </DialogDescription>
        </DialogHeader>
        {row.attempts.length > 1 && (
          <TabsList>
            {row.attempts.map((item, i) => (
              <TabsTrigger key={item.id} active={i === index} onClick={() => setIndex(i)}>
                <span className={cn("h-1.5 w-1.5 rounded-full", item.status === "passed" ? "bg-emerald-500" : "bg-rose-500")} />
                Attempt {item.attempt}
              </TabsTrigger>
            ))}
          </TabsList>
        )}
        {!attempt ? (
          <p className="text-xs text-zinc-500">Not run yet.</p>
        ) : (
          <div className="space-y-4">
            <AttemptMetrics metrics={attempt.metrics} />
            {attempt.error && (
              <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{attempt.error}</p>
            )}
            <section className="space-y-1.5">
              <h4 className="text-xs font-semibold text-zinc-700">Verdicts</h4>
              <ScoreList scores={attempt.scores} />
            </section>
            {attempt.trajectory.length > 0 && (
              <section className="space-y-1.5">
                <h4 className="text-xs font-semibold text-zinc-700">Trajectory</h4>
                <AgentTrace steps={attempt.trajectory} />
              </section>
            )}
            <section className="space-y-1.5">
              <h4 className="text-xs font-semibold text-zinc-700">Answer</h4>
              <div className="rounded-lg border border-zinc-200 px-3 py-2 text-sm">
                {attempt.output ? <MarkdownRenderer content={attempt.output} /> : <span className="text-xs text-zinc-400">Empty answer</span>}
              </div>
            </section>
            {row.item.expected_output && (
              <section className="space-y-1.5">
                <h4 className="text-xs font-semibold text-zinc-700">Expected answer</h4>
                <p className="whitespace-pre-wrap rounded-lg bg-zinc-50 px-3 py-2 text-xs text-zinc-700">{row.item.expected_output}</p>
              </section>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
