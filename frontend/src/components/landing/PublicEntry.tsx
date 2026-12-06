"use client";

import React, { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { LoginView } from "@/components/auth/LoginView";
import { SetupView } from "@/components/auth/SetupView";
import { useAuth } from "@/contexts/AuthContext";
import { LandingPage } from "./LandingPage";

type PublicView = "landing" | "signin" | "signup";

// [Deep Links] Email links (verification, password reset, invitation) must land on the form
const AUTH_LINK_PARAMS = ["verify_token", "reset_token", "invite_token"];

function hasAuthLinkParam(): boolean {
  if (typeof window === "undefined") return false;
  const params = new URLSearchParams(window.location.search);
  return AUTH_LINK_PARAMS.some((name) => params.has(name));
}

/**
 * Entry point for signed-out visitors: the marketing landing page, or the auth forms when
 * the visitor asked to sign in, followed an email link, or the instance needs its first admin.
 */
export function PublicEntry() {
  const { needsSetup, deploymentMode } = useAuth();
  const [view, setView] = useState<PublicView>(() => (hasAuthLinkParam() ? "signin" : "landing"));
  // [Self-Hosted] A private instance has no marketing page: people come to sign in
  const isSelfHosted = deploymentMode === "self_hosted";

  if (needsSetup) {
    return <SetupView />;
  }

  if (view === "landing" && !isSelfHosted) {
    return (
      <LandingPage onSignIn={() => setView("signin")} onGetStarted={() => setView("signup")} />
    );
  }

  return (
    <div className="relative">
      {!isSelfHosted && (
        <button
          type="button"
          onClick={() => setView("landing")}
          className="absolute left-4 top-4 z-10 flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-zinc-600 transition-colors hover:bg-zinc-200/60 hover:text-zinc-900 cursor-pointer"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to home
        </button>
      )}
      {/* [Reset] Keyed so switching between sign-in and sign-up remounts the right form */}
      <LoginView key={view} initialView={view === "signup" ? "signup" : "signin"} />
    </div>
  );
}
