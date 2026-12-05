import React from "react";
import { Check, Globe, Loader2, ShieldAlert } from "lucide-react";

const TURN_STATS: [string, string][] = [
  ["tokens", "3.4K in · 286 out"],
  ["cost", "$0.0193"],
  ["latency", "2.31 s"],
  ["first token", "418 ms"],
];

const TRACE: [string, string, string][] = [
  ["chat", "0%", "38%"],
  ["orders.get_payments", "38%", "18%"],
  ["chat", "56%", "30%"],
];

/**
 * The product in use: a conversation with a tool call, a pending approval, and the turn's
 * numbers. Static markup in the landing's theme tokens.
 */
export const HeroProductMock: React.FC = () => (
  <div className="mx-auto max-w-5xl overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface) shadow-[0_1px_0_var(--lp-border),0_24px_48px_-24px_rgba(0,0,0,0.25)]">
    <div className="flex items-center justify-between border-b border-(--lp-border) px-4 py-2.5">
      <span className="font-mono text-[11px] text-(--lp-subtle)">support-agent · claude-opus-5-5</span>
      <span className="font-mono text-[11px] text-(--lp-subtle)">playground</span>
    </div>

    <div className="grid md:grid-cols-[1fr_260px]">
      <div className="min-w-0 space-y-5 p-4 sm:p-6">
        <div>
          <p className="font-mono text-[11px] text-(--lp-subtle)">you</p>
          <p className="mt-1 text-[15px]">
            Customer says order 48213 was charged twice. Check it and refund the duplicate.
          </p>
        </div>

        <div className="space-y-3">
          <p className="font-mono text-[11px] text-(--lp-subtle)">agent</p>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border border-(--lp-border) bg-(--lp-bg-alt) px-3 py-2 font-mono text-[12px]">
            <Globe className="h-3.5 w-3.5 text-(--lp-muted)" />
            <span>orders.get_payments</span>
            <span className="hidden text-(--lp-subtle) sm:inline">order_id=48213</span>
            <Check className="ml-auto h-3.5 w-3.5 text-emerald-600" />
            <span className="text-(--lp-subtle)">412 ms</span>
          </div>
          <p className="text-[15px] leading-relaxed text-(--lp-muted)">
            Two captures of <span className="text-(--lp-fg)">$129.00</span>, two seconds apart.
            The second comes from a payment retry. I need a go-ahead to refund it.
          </p>
          <div className="rounded-md border border-(--lp-accent) bg-(--lp-accent-soft) p-3">
            <p className="flex items-center gap-2 font-mono text-[12px] text-(--lp-accent)">
              <ShieldAlert className="h-3.5 w-3.5" />
              approval required · payments.refund
            </p>
            <p className="mt-1.5 text-[13px] text-(--lp-muted)">
              Refund $129.00 on capture ch_9f2c. Policy: refunds need a person.
            </p>
            <div className="mt-3 flex gap-2">
              <span className="rounded bg-(--lp-accent) px-2.5 py-1 font-mono text-[11px] text-(--lp-accent-fg)">
                approve
              </span>
              <span className="rounded border border-(--lp-border-strong) px-2.5 py-1 font-mono text-[11px]">
                reject
              </span>
            </div>
          </div>
          <p className="flex items-center gap-2 font-mono text-[11px] text-(--lp-subtle)">
            <Loader2 className="h-3 w-3 animate-spin" />
            waiting for a decision
          </p>
        </div>
      </div>

      <aside className="hidden border-l border-(--lp-border) bg-(--lp-bg-alt) p-5 md:block">
        <p className="font-mono text-[11px] uppercase tracking-wider text-(--lp-subtle)">this turn</p>
        <dl className="mt-3 space-y-2.5">
          {TURN_STATS.map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3 font-mono text-[12px]">
              <dt className="text-(--lp-subtle)">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-7 font-mono text-[11px] uppercase tracking-wider text-(--lp-subtle)">trace</p>
        <div className="mt-3 space-y-2.5">
          {TRACE.map(([label, offset, width], index) => (
            <div key={index}>
              <p className="font-mono text-[11px] text-(--lp-muted)">{label}</p>
              <div className="mt-1 h-1 rounded-full bg-(--lp-border)">
                <div
                  className={index === 1 ? "h-1 rounded-full bg-(--lp-accent)" : "h-1 rounded-full bg-(--lp-fg)"}
                  style={{ marginLeft: offset, width }}
                />
              </div>
            </div>
          ))}
        </div>
        <p className="mt-7 border-t border-(--lp-border) pt-4 font-mono text-[11px] text-(--lp-muted)">
          dlp · 1 card number redacted
        </p>
      </aside>
    </div>
  </div>
);
