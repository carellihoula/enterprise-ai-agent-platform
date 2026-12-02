import React from "react";
import { Em, LandingButton, MonoLabel } from "./LandingPrimitives";
import { HeroProductMock } from "./mocks/HeroProductMock";

interface HeroSectionProps {
  onGetStarted: () => void;
}

/**
 * Hero: plain-spoken promise, monospace calls to action and the product in use.
 */
export const HeroSection: React.FC<HeroSectionProps> = ({ onGetStarted }) => (
  <section id="top" className="relative overflow-hidden">
    {/* [Texture] Dot matrix fading towards the edges; quieter than a gradient glow */}
    <div
      aria-hidden="true"
      className="absolute inset-0 [background-image:radial-gradient(var(--lp-dot)_1px,transparent_1px)] [background-size:18px_18px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_30%,black,transparent)]"
    />

    <div className="relative mx-auto max-w-6xl px-4 pb-20 pt-16 sm:px-6 sm:pt-24">
      <div className="mx-auto max-w-3xl text-center">
        <MonoLabel>Any model · Your infrastructure · Every action on record</MonoLabel>

        <h1 className="mt-6 text-[42px] font-semibold leading-[1.05] tracking-tight text-balance sm:text-[64px]">
          AI agents that answer <Em>to you</Em>.
        </h1>

        <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-(--lp-muted) text-pretty">
          Give agents your tools and your models. Decide what they may touch, approve what
          matters, and see what every answer cost.
        </p>
        <p className="mx-auto mt-3 font-mono text-[13px] text-(--lp-subtle)">
          No lock-in. No black box. Self-host it if you like.
        </p>

        <div className="mt-9 flex flex-col justify-center gap-3 sm:flex-row">
          <LandingButton onClick={onGetStarted} className="w-full sm:w-auto">
            Get started free
          </LandingButton>
          <a
            href="#quick-start"
            className="inline-flex h-11 w-full items-center justify-center rounded-md border border-(--lp-border-strong) px-5 font-mono text-[13px] font-medium transition-colors hover:bg-(--lp-bg-alt) sm:w-auto"
          >
            Self-host it
          </a>
        </div>
      </div>

      <div className="mt-16 sm:mt-20">
        <HeroProductMock />
      </div>
    </div>
  </section>
);
