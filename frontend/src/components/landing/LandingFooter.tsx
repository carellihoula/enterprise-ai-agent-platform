import React from "react";
import { BrandMark } from "./BrandMark";
import { BRAND_NAME, FOOTER_COLUMNS } from "./landingContent";

interface LandingFooterProps {
  dark: boolean;
  onSignIn: () => void;
  onGetStarted: () => void;
}

/**
 * Footer with brand line, anchor link columns and account shortcuts.
 */
export const LandingFooter: React.FC<LandingFooterProps> = ({ dark, onSignIn, onGetStarted }) => (
  <footer className="border-t border-(--lp-border) bg-(--lp-bg-alt)">
    <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-[2fr_1fr_1fr_1fr]">
      <div>
        <div className="flex items-center gap-2.5">
          <BrandMark inverted={dark} className="h-7 w-7" />
          <span className="text-sm font-semibold">{BRAND_NAME}</span>
        </div>
        <p className="mt-4 max-w-xs text-[14px] leading-relaxed text-(--lp-muted)">
          AI agents on your models, your tools and your terms.
        </p>
      </div>
      {FOOTER_COLUMNS.map((column) => (
        <div key={column.title}>
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-(--lp-subtle)">
            {column.title}
          </p>
          <ul className="mt-4 space-y-2.5">
            {column.links.map((link) => (
              <li key={link.href}>
                <a href={link.href} className="text-[14px] text-(--lp-muted) hover:text-(--lp-fg)">
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-(--lp-subtle)">Account</p>
        <ul className="mt-4 space-y-2.5">
          <li>
            <button type="button" onClick={onSignIn} className="text-[14px] text-(--lp-muted) hover:text-(--lp-fg) cursor-pointer">
              Sign in
            </button>
          </li>
          <li>
            <button type="button" onClick={onGetStarted} className="text-[14px] text-(--lp-muted) hover:text-(--lp-fg) cursor-pointer">
              Create an account
            </button>
          </li>
        </ul>
      </div>
    </div>
    <div className="border-t border-(--lp-border)">
      <p className="mx-auto max-w-6xl px-4 py-6 font-mono text-[11px] text-(--lp-subtle) sm:px-6">
        © {new Date().getFullYear()} {BRAND_NAME}
      </p>
    </div>
  </footer>
);
