import React from "react";
import { Em, LandingButton } from "./LandingPrimitives";

interface FinalCtaProps {
  onGetStarted: () => void;
  onSignIn: () => void;
}

/**
 * Closing call to action before the footer.
 */
export const FinalCta: React.FC<FinalCtaProps> = ({ onGetStarted, onSignIn }) => (
  <section className="border-t border-(--lp-border)">
    <div className="mx-auto max-w-6xl px-4 py-24 text-center sm:px-6">
      <h2 className="mx-auto max-w-2xl text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
        Put one agent to work <Em>this week</Em>.
      </h2>
      <p className="mx-auto mt-5 max-w-lg text-base text-(--lp-muted)">
        Free workspace, your own model key, ten minutes. Bring the team when it proves itself.
      </p>
      <div className="mt-9 flex flex-col justify-center gap-3 sm:flex-row">
        <LandingButton onClick={onGetStarted} className="w-full sm:w-auto">
          Get started free
        </LandingButton>
        <LandingButton tone="secondary" onClick={onSignIn} className="w-full sm:w-auto">
          Sign in
        </LandingButton>
      </div>
    </div>
  </section>
);
