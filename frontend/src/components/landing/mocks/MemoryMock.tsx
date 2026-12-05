import React from "react";

const LONG_TERM: [string, string][] = [
  ["semantic", "Prefers answers in French, with a one-line summary first."],
  ["episodic", "Escalated the Acme invoice dispute to finance on March 3."],
  ["procedural", "Check the order API before quoting a delivery date."],
];

/**
 * The two memory layers: rolling conversation summary and durable long-term facts.
 */
export const MemoryMock: React.FC = () => (
  <div className="overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface)">
    <div className="border-b border-(--lp-border) p-4">
      <div className="flex justify-between font-mono text-[11px] text-(--lp-subtle)">
        <span>working memory</span>
        <span>history budget 82%</span>
      </div>
      <div className="mt-2 h-1 rounded-full bg-(--lp-border)">
        <div className="h-1 w-[82%] rounded-full bg-(--lp-accent)" />
      </div>
      <p className="mt-3 text-[14px] leading-relaxed text-(--lp-muted)">
        <span className="font-mono text-[11px] text-(--lp-subtle)">summary · </span>
        Moving 40 seats to the Team plan. Needs SSO with Entra ID and an invoice in EUR before
        Friday.
      </p>
    </div>
    <div className="p-4">
      <p className="font-mono text-[11px] text-(--lp-subtle)">long-term memory</p>
      <ul className="mt-2 divide-y divide-(--lp-border)">
        {LONG_TERM.map(([type, text]) => (
          <li key={type} className="grid grid-cols-[88px_1fr] gap-3 py-2.5">
            <span className="font-mono text-[11px] leading-6 text-(--lp-accent)">{type}</span>
            <span className="text-[14px] leading-6">{text}</span>
          </li>
        ))}
      </ul>
    </div>
  </div>
);
