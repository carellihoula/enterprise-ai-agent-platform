import React from "react";
import { Em, LandingSection } from "./LandingPrimitives";
import { SECURITY_ITEMS } from "./landingContent";

/**
 * Security and governance controls, listed as a hairline grid.
 */
export const SecuritySection: React.FC = () => (
  <LandingSection
    id="security"
    label="Security"
    title={
      <>
        Built for the people who have to <Em>sign off</Em>.
      </>
    }
    description="Isolation, access control and an audit log in every workspace, from the first day. Not a premium tier."
  >
    <div className="grid border-l border-t border-(--lp-border) sm:grid-cols-2 lg:grid-cols-3">
      {SECURITY_ITEMS.map(({ icon: Icon, title, description }) => (
        <article key={title} className="flex gap-4 border-b border-r border-(--lp-border) p-6">
          <Icon className="mt-0.5 h-4 w-4 shrink-0 text-(--lp-accent)" />
          <div>
            <h3 className="text-[15px] font-semibold">{title}</h3>
            <p className="mt-1.5 text-[14px] leading-relaxed text-(--lp-muted)">{description}</p>
          </div>
        </article>
      ))}
    </div>
  </LandingSection>
);
