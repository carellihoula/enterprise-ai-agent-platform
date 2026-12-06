"use client";

import React, { useState } from "react";
import { Building2, Loader2 } from "lucide-react";
import { discoverOidc, getBackendOrigin } from "@/lib/api";

interface SsoButtonProps {
  /** Name of the identity provider, chosen by the administrator. */
  label: string;
  onInfoMessage: (message: string) => void;
}

/** "Continue with <provider>" button for the enterprise single sign-on of this instance. */
export const SsoButton: React.FC<SsoButtonProps> = ({ label, onInfoMessage }) => {
  const [isRedirecting, setIsRedirecting] = useState(false);

  const start = async () => {
    setIsRedirecting(true);
    try {
      // [SSO Branch] No provider name: the backend uses the instance's identity provider
      const res = await discoverOidc({});
      if (res.configured && res.authorize_url) {
        window.location.assign(`${getBackendOrigin()}${res.authorize_url}`);
        return;
      }
      onInfoMessage(res.message || "Single sign-on is not available.");
    } catch (err) {
      onInfoMessage(err instanceof Error ? err.message : "Single sign-on is not available.");
    }
    setIsRedirecting(false);
  };

  return (
    <button
      type="button"
      onClick={start}
      disabled={isRedirecting}
      className="w-full h-[36px] inline-flex items-center justify-center gap-2 px-[14px] border border-[#d1d9e0] rounded-[6px] bg-white text-[13px] font-medium text-[#1f2328] hover:bg-[#f6f8fa] disabled:opacity-60 cursor-pointer"
    >
      {isRedirecting ? (
        <Loader2 className="w-[15px] h-[15px] animate-spin" />
      ) : (
        <Building2 className="w-[15px] h-[15px]" />
      )}
      <span>Continue with {label}</span>
    </button>
  );
};
