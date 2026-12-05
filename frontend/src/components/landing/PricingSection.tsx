import React from "react";
import { cn } from "@/lib/utils";
import { LandingButton, LandingSection } from "./LandingPrimitives";
import { PRICING_PLANS } from "./landingContent";

interface PricingSectionProps {
  onGetStarted: () => void;
}

/**
 * Personal, team and enterprise plans side by side, separated by hairlines.
 */
export const PricingSection: React.FC<PricingSectionProps> = ({ onGetStarted }) => (
  <LandingSection
    id="pricing"
    label="Pricing"
    title="Free to start. Fair as you grow."
    description="You always use your own model keys and pay your provider directly for tokens. We add nothing on top."
  >
    <div className="grid overflow-hidden rounded-xl border border-(--lp-border-strong) lg:grid-cols-3">
      {PRICING_PLANS.map((plan, index) => (
        <article
          key={plan.name}
          className={cn(
            "flex flex-col p-7 sm:p-8",
            index > 0 && "border-t border-(--lp-border-strong) lg:border-l lg:border-t-0",
            plan.highlighted ? "bg-(--lp-invert-bg) text-(--lp-invert-fg)" : "bg-(--lp-surface)",
          )}
        >
          <div className="flex items-center justify-between">
            <h3 className="font-mono text-[12px] uppercase tracking-[0.14em]">{plan.name}</h3>
            {plan.highlighted && (
              <span className="rounded-full bg-(--lp-accent) px-2.5 py-0.5 font-mono text-[10px] text-(--lp-accent-fg)">
                for teams
              </span>
            )}
          </div>
          <p className="mt-6 whitespace-nowrap text-4xl font-semibold tracking-tight">{plan.price}</p>
          <p className="mt-1 font-mono text-[12px] opacity-60">{plan.cadence}</p>
          <p className="mt-5 text-[15px] opacity-80">{plan.description}</p>
          <ul className="mt-6 flex-1 space-y-2.5 text-[14px]">
            {plan.features.map((feature) => (
              <li key={feature} className="flex gap-2.5">
                <span className="text-(--lp-accent)">+</span>
                <span className="opacity-90">{feature}</span>
              </li>
            ))}
          </ul>
          <LandingButton
            onClick={onGetStarted}
            tone={plan.highlighted ? "primary" : "secondary"}
            className="mt-9 w-full"
          >
            {plan.cta}
          </LandingButton>
        </article>
      ))}
    </div>
  </LandingSection>
);
