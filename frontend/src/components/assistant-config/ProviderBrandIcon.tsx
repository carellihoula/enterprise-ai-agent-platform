import React, { useId } from "react";
import { Server, Zap } from "lucide-react";

interface ProviderBrandIconProps {
  providerId: string;
  className?: string;
}

/**
 * Renders the brand icon for each supported LLM provider.
 */
export const ProviderBrandIcon: React.FC<ProviderBrandIconProps> = ({
  providerId,
  className = "w-4 h-4",
}) => {
  // [SVG Scope] Use a unique gradient ID per instance so hidden tabs in the DOM do not break url(#...)
  const geminiGradId = useId();

  switch (providerId) {
    case "gemini":
      return (
        <svg viewBox="0 0 24 24" className={className} fill="none" aria-hidden="true">
          <defs>
            <linearGradient id={geminiGradId} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#4285F4" />
              <stop offset="50%" stopColor="#9B72CB" />
              <stop offset="100%" stopColor="#D96570" />
            </linearGradient>
          </defs>
          <path
            d="M12 2C12.3 7.4 16.6 11.7 22 12C16.6 12.3 12.3 16.6 12 22C11.7 16.6 7.4 12.3 2 12C7.4 11.7 11.7 7.4 12 2Z"
            fill={`url(#${geminiGradId})`}
          />
        </svg>
      );

    case "openai":
      return (
        <svg viewBox="0 0 24 24" className={className} fill="currentColor" aria-hidden="true">
          <path d="M22.28 9.82a5.98 5.98 0 0 0-.52-4.91 6.05 6.05 0 0 0-6.51-2.9A6.07 6.07 0 0 0 4.98 4.18a5.98 5.98 0 0 0-4 2.9 6.05 6.05 0 0 0 .74 7.1 5.98 5.98 0 0 0 .51 4.91 6.05 6.05 0 0 0 6.51 2.9A5.98 5.98 0 0 0 13.26 24a6.06 6.06 0 0 0 5.77-4.2 5.99 5.99 0 0 0 4-2.9 6.06 6.06 0 0 0-.75-7.08Zm-9.02 12.61a4.48 4.48 0 0 1-2.88-1.04l.14-.08 4.78-2.76a.79.79 0 0 0 .4-.68v-6.74l2.02 1.17a.07.07 0 0 1 .04.06v5.58a4.5 4.5 0 0 1-4.5 4.49Zm-9.66-4.13a4.47 4.47 0 0 1-.54-3.01l.14.08 4.78 2.76a.77.77 0 0 0 .78 0l5.84-3.37v2.33a.08.08 0 0 1-.03.06L9.74 19.95a4.5 4.5 0 0 1-6.14-1.65ZM2.34 7.9a4.49 4.49 0 0 1 2.37-1.97V11.6a.77.77 0 0 0 .39.68l5.81 3.35-2.02 1.17a.08.08 0 0 1-.07 0l-4.83-2.79A4.5 4.5 0 0 1 2.34 7.9Zm16.6 3.86-5.84-3.37 2.02-1.16a.08.08 0 0 1 .07 0l4.83 2.79a4.49 4.49 0 0 1-.69 8.1v-5.68a.79.79 0 0 0-.39-.68Zm2.01-3.02-.14-.09-4.77-2.78a.78.78 0 0 0-.79 0L9.41 9.23V6.9a.07.07 0 0 1 .03-.06l4.83-2.79a4.5 4.5 0 0 1 6.68 4.66ZM8.31 12.86l-2.02-1.16a.08.08 0 0 1-.04-.06V6.06a4.5 4.5 0 0 1 7.38-3.45l-.14.08-4.78 2.76a.79.79 0 0 0-.4.68v6.73Zm1.1-2.37 2.6-1.5 2.6 1.5v3l-2.6 1.5-2.6-1.5v-3Z" />
        </svg>
      );

    case "anthropic":
      return (
        <svg viewBox="0 0 24 24" className={className} fill="#D97757" aria-hidden="true">
          <path d="M13.83 3.5h3.14L22 20.5h-3.14l-5.03-17ZM7.03 3.5h3.28L15.34 20.5h-3.1l-.99-3.5H6.07l-.99 3.5H2L7.03 3.5Zm3.41 10.65L8.66 7.82l-1.78 6.33h3.56Z" />
        </svg>
      );

    case "mistral":
      return (
        <svg viewBox="0 0 24 24" className={className} fill="none" aria-hidden="true">
          <rect x="2" y="4" width="4" height="4" fill="#FFD800" />
          <rect x="18" y="4" width="4" height="4" fill="#FFD800" />
          <rect x="2" y="8" width="8" height="4" fill="#FFAF00" />
          <rect x="14" y="8" width="8" height="4" fill="#FFAF00" />
          <rect x="2" y="12" width="20" height="4" fill="#FF8205" />
          <rect x="2" y="16" width="4" height="4" fill="#FA500F" />
          <rect x="10" y="16" width="4" height="4" fill="#FA500F" />
          <rect x="18" y="16" width="4" height="4" fill="#FA500F" />
        </svg>
      );

    case "groq":
      return <Zap className={`${className} text-[#F55036] fill-[#F55036]`} aria-hidden="true" />;

    case "openrouter":
      return (
        <svg
          viewBox="0 0 24 24"
          className={className}
          fill="none"
          stroke="#6466F1"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <circle cx="5" cy="12" r="2.2" fill="#6466F1" stroke="none" />
          <circle cx="19" cy="6" r="2.2" fill="#6466F1" stroke="none" />
          <circle cx="19" cy="18" r="2.2" fill="#6466F1" stroke="none" />
          <path d="M7.2 12h4.3l5.3-5.2" />
          <path d="M11.5 12l5.3 5.2" />
        </svg>
      );

    default:
      return <Server className={className} />;
  }
};
