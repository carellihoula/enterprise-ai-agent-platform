import React from "react";
import { LandingSection, MonoLabel } from "./LandingPrimitives";
import { DEPLOYMENT_OPTIONS, ROADMAP } from "./landingContent";

/**
 * Where the platform runs (hosted or self-hosted), then what is coming next.
 */
export const DeploymentSection: React.FC = () => (
  <LandingSection
    id="deployment"
    label="Deployment"
    title="Our servers or yours. Same product."
    alt
  >
    <div className="grid gap-4 lg:grid-cols-2">
      {DEPLOYMENT_OPTIONS.map(({ icon: Icon, title, description, points }) => (
        <article key={title} className="rounded-xl border border-(--lp-border-strong) bg-(--lp-surface) p-7">
          <div className="flex items-center gap-3">
            <Icon className="h-5 w-5 text-(--lp-accent)" />
            <h3 className="text-lg font-semibold">{title}</h3>
          </div>
          <p className="mt-3 text-[15px] text-(--lp-muted)">{description}</p>
          <ul className="mt-5 space-y-2 border-t border-(--lp-border) pt-5 font-mono text-[12.5px] text-(--lp-muted)">
            {points.map((point) => (
              <li key={point} className="flex gap-2">
                <span className="text-(--lp-accent)">→</span>
                {point}
              </li>
            ))}
          </ul>
        </article>
      ))}
    </div>

    <div className="mt-14">
      <MonoLabel className="text-(--lp-subtle)">Next on the roadmap</MonoLabel>
      <div className="mt-4 grid border-l border-t border-dashed border-(--lp-border-strong) md:grid-cols-3">
        {ROADMAP.map(({ icon: Icon, title, description }) => (
          <article key={title} className="border-b border-r border-dashed border-(--lp-border-strong) p-6">
            <div className="flex items-center justify-between">
              <Icon className="h-4 w-4 text-(--lp-muted)" />
              <span className="font-mono text-[10px] uppercase tracking-wider text-(--lp-subtle)">
                coming soon
              </span>
            </div>
            <h3 className="mt-4 text-[15px] font-semibold">{title}</h3>
            <p className="mt-1.5 text-[14px] leading-relaxed text-(--lp-muted)">{description}</p>
          </article>
        ))}
      </div>
    </div>
  </LandingSection>
);
