"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { CapabilitiesSection } from "./CapabilitiesSection";
import { DeploymentSection } from "./DeploymentSection";
import { FaqSection } from "./FaqSection";
import { FeatureShowcase } from "./FeatureShowcase";
import { FinalCta } from "./FinalCta";
import { HeroSection } from "./HeroSection";
import { LandingFooter } from "./LandingFooter";
import { landingSerif } from "./landingFonts";
import { LandingNavbar } from "./LandingNavbar";
import { PricingSection } from "./PricingSection";
import { ProviderStrip } from "./ProviderStrip";
import { QuickStartSection } from "./QuickStartSection";
import { SecuritySection } from "./SecuritySection";
import { UseCasesSection } from "./UseCasesSection";
import { useLandingTheme } from "./useLandingTheme";

interface LandingPageProps {
  /** Opens the sign-in form. */
  onSignIn: () => void;
  /** Opens the account creation form. */
  onGetStarted: () => void;
}

/**
 * Public landing page shown to signed-out visitors, in light or dark theme.
 */
export function LandingPage({ onSignIn, onGetStarted }: LandingPageProps) {
  const [theme, toggleTheme] = useLandingTheme();

  return (
    // [Theme Scope] Tokens live on this root only, so the signed-in app is never affected
    <div
      data-theme={theme}
      className={cn(
        "lp min-h-screen w-full font-sans antialiased transition-colors",
        landingSerif.variable,
      )}
    >
      <LandingNavbar
        theme={theme}
        onToggleTheme={toggleTheme}
        onSignIn={onSignIn}
        onGetStarted={onGetStarted}
      />
      <main>
        <HeroSection onGetStarted={onGetStarted} />
        <ProviderStrip />
        <QuickStartSection />
        <CapabilitiesSection />
        <FeatureShowcase />
        <UseCasesSection />
        <SecuritySection />
        <DeploymentSection />
        <PricingSection onGetStarted={onGetStarted} />
        <FaqSection />
        <FinalCta onGetStarted={onGetStarted} onSignIn={onSignIn} />
      </main>
      <LandingFooter dark={theme === "dark"} onSignIn={onSignIn} onGetStarted={onGetStarted} />
    </div>
  );
}
