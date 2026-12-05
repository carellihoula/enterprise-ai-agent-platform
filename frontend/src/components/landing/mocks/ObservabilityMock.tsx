import React from "react";

const KPIS: [string, string][] = [
  ["cost", "$412.80"],
  ["tokens", "38.2M"],
  ["p50", "1.84 s"],
  ["errors", "0.4%"],
];

const BARS = [34, 52, 41, 63, 58, 77, 70, 88, 64, 81, 92, 74];

const BY_AGENT: [string, string, string][] = [
  ["support-agent", "$168.20", "100%"],
  ["legal-review", "$97.45", "58%"],
  ["sales-brief", "$81.10", "48%"],
  ["hr-assistant", "$66.05", "39%"],
];

/**
 * The usage dashboard in miniature: headline numbers, weekly cost and cost per agent.
 */
export const ObservabilityMock: React.FC = () => (
  <div className="overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface)">
    <div className="grid grid-cols-4 border-b border-(--lp-border)">
      {KPIS.map(([label, value], index) => (
        <div key={label} className={index > 0 ? "border-l border-(--lp-border) p-3" : "p-3"}>
          <p className="font-mono text-[11px] text-(--lp-subtle)">{label}</p>
          <p className="mt-1 text-[15px] font-semibold sm:text-base">{value}</p>
        </div>
      ))}
    </div>
    <div className="border-b border-(--lp-border) p-4">
      <p className="font-mono text-[11px] text-(--lp-subtle)">cost · last 12 weeks</p>
      <div className="mt-3 flex h-24 items-end gap-1.5" aria-hidden="true">
        {BARS.map((height, index) => (
          <div
            key={index}
            className={index === BARS.length - 2 ? "flex-1 bg-(--lp-accent)" : "flex-1 bg-(--lp-fg) opacity-80"}
            style={{ height: `${height}%` }}
          />
        ))}
      </div>
    </div>
    <div className="p-4">
      <p className="font-mono text-[11px] text-(--lp-subtle)">by agent</p>
      <ul className="mt-2 space-y-2.5">
        {BY_AGENT.map(([name, cost, width]) => (
          <li key={name}>
            <div className="flex justify-between font-mono text-[12px]">
              <span>{name}</span>
              <span className="text-(--lp-muted)">{cost}</span>
            </div>
            <div className="mt-1 h-1 bg-(--lp-border)">
              <div className="h-1 bg-(--lp-muted)" style={{ width }} />
            </div>
          </li>
        ))}
      </ul>
    </div>
  </div>
);
