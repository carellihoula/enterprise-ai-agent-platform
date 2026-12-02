import React from "react";
import { Em, LandingSection } from "./LandingPrimitives";
import { CAPABILITIES } from "./landingContent";

/**
 * Numbered capability grid drawn with hairlines, like a spec sheet.
 */
export const CapabilitiesSection: React.FC = () => (
  <LandingSection
    id="product"
    label="What it does"
    title={
      <>
        Six things a production agent <Em>actually</Em> needs.
      </>
    }
    description="Not a chat box on top of an API key. The plumbing around the model that makes it safe to hand to your colleagues."
  >
    <div className="grid border-l border-t border-(--lp-border) sm:grid-cols-2 lg:grid-cols-3">
      {CAPABILITIES.map((capability, index) => (
        <article
          key={capability.title}
          className="border-b border-r border-(--lp-border) p-6 transition-colors hover:bg-(--lp-bg-alt) sm:p-7"
        >
          <p className="font-mono text-[11px] text-(--lp-subtle)">{String(index + 1).padStart(2, "0")}</p>
          <h3 className="mt-6 text-lg font-semibold tracking-tight">{capability.title}</h3>
          <p className="mt-2 text-[15px] leading-relaxed text-(--lp-muted)">{capability.description}</p>
        </article>
      ))}
    </div>
  </LandingSection>
);
