"use client";

import React, { useState } from "react";
import { Menu, Moon, Sun, X } from "lucide-react";
import { BrandMark } from "./BrandMark";
import { LandingButton } from "./LandingPrimitives";
import { BRAND_SHORT, NAV_LINKS } from "./landingContent";
import type { LandingTheme } from "./useLandingTheme";

interface LandingNavbarProps {
  theme: LandingTheme;
  onToggleTheme: () => void;
  onSignIn: () => void;
  onGetStarted: () => void;
}

/**
 * Sticky top bar: brand, monospace section links, theme toggle and auth actions.
 */
export const LandingNavbar: React.FC<LandingNavbarProps> = ({
  theme,
  onToggleTheme,
  onSignIn,
  onGetStarted,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const themeLabel = theme === "dark" ? "Switch to light mode" : "Switch to dark mode";

  return (
    <header className="sticky top-0 z-50 border-b border-(--lp-border) bg-(--lp-bg)/85 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <a href="#top" className="flex items-center gap-2.5" aria-label={`${BRAND_SHORT} home`}>
          <BrandMark inverted={theme === "dark"} className="h-7 w-7" />
          <span className="text-[15px] font-semibold tracking-tight">{BRAND_SHORT}</span>
        </a>

        <nav className="hidden items-center gap-6 lg:flex" aria-label="Main">
          {NAV_LINKS.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="font-mono text-[12px] text-(--lp-muted) transition-colors hover:text-(--lp-fg)"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={themeLabel}
            title={themeLabel}
            className="grid h-9 w-9 place-items-center rounded-md text-(--lp-muted) transition-colors hover:bg-(--lp-bg-alt) hover:text-(--lp-fg) cursor-pointer"
          >
            <ThemeIcon className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onSignIn}
            className="hidden h-9 rounded-md px-3 font-mono text-[12px] text-(--lp-muted) hover:text-(--lp-fg) sm:block cursor-pointer"
          >
            Sign in
          </button>
          <LandingButton onClick={onGetStarted} className="hidden h-9 px-4 text-[12px] sm:inline-flex">
            Get started
          </LandingButton>
          <button
            type="button"
            onClick={() => setIsOpen((open) => !open)}
            aria-expanded={isOpen}
            aria-label={isOpen ? "Close menu" : "Open menu"}
            className="grid h-9 w-9 place-items-center rounded-md text-(--lp-muted) hover:bg-(--lp-bg-alt) lg:hidden cursor-pointer"
          >
            {isOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {isOpen && (
        <div className="border-t border-(--lp-border) bg-(--lp-bg) px-4 pb-5 pt-2 lg:hidden">
          <nav className="flex flex-col" aria-label="Mobile">
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                onClick={() => setIsOpen(false)}
                className="border-b border-(--lp-border) py-3 font-mono text-[13px] text-(--lp-muted) hover:text-(--lp-fg)"
              >
                {link.label}
              </a>
            ))}
          </nav>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:hidden">
            <LandingButton tone="secondary" onClick={onSignIn}>
              Sign in
            </LandingButton>
            <LandingButton onClick={onGetStarted}>Get started</LandingButton>
          </div>
        </div>
      )}
    </header>
  );
};
