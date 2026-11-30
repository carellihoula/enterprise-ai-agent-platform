"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Check, ChevronLeft, Mail } from "lucide-react";
import { toast } from "@/components/ui/toast";
import { resendVerificationEmail } from "@/lib/api";

interface VerifyEmailTokenViewProps {
  token: string;
  onVerify: (token: string) => Promise<void>;
  onBack: () => void;
}

// [StrictMode Guard] Deduplicate one-time verification calls across React StrictMode double-mounts
const _verifyPromises = new Map<string, Promise<void>>();

/**
 * Consumes a one-time email verification token from the URL and signs the user in.
 */
export const VerifyEmailTokenView: React.FC<VerifyEmailTokenViewProps> = ({
  token,
  onVerify,
  onBack,
}) => {
  const [status, setStatus] = useState<"verifying" | "error">("verifying");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let promise = _verifyPromises.get(token);
    if (!promise) {
      promise = onVerify(token);
      _verifyPromises.set(token, promise);
    }

    promise
      .then(() => {
        // [Security] Strip the one-time verification token from the browser URL once consumed
        if (typeof window !== "undefined") {
          window.history.replaceState({}, "", window.location.pathname);
        }
      })
      .catch((err) => {
        if (!active) return;
        const msg = err instanceof Error ? err.message : "Invalid or expired verification link.";
        setErrorMsg(msg);
        setStatus("error");
      });

    return () => {
      active = false;
    };
  }, [token, onVerify]);

  return (
    <>
      <button
        type="button"
        onClick={onBack}
        className="self-start inline-flex items-center gap-1 text-[13px] text-[#59636e] hover:text-[#1f2328] cursor-pointer"
      >
        <ChevronLeft className="w-[14px] h-[14px]" />
        <span>Back to sign in</span>
      </button>

      <div className="flex flex-col">
        <h1 className="m-0 text-[22px] leading-[1.25] font-semibold tracking-[-0.02em] text-[#1f2328]">
          Email verification
        </h1>
        <p className="mt-1 text-[#59636e]">
          {status === "verifying"
            ? "Confirming your email address…"
            : "We could not verify your email address."}
        </p>
      </div>

      {status === "verifying" ? (
        <div className="flex items-center gap-3 px-3 py-3 border border-[#d1d9e0] rounded-[8px] bg-[#f6f8fa] text-[13px] text-[#1f2328]">
          <span className="inline-block w-[14px] h-[14px] border-2 border-[#1f2328] border-t-transparent rounded-full animate-spin shrink-0" />
          <span>Activating your account…</span>
        </div>
      ) : (
        <div
          role="alert"
          className="flex gap-[10px] items-start px-3 py-[10px] border border-[#cf222e] rounded-[8px] bg-[#ffebe9] text-[13px]"
        >
          <AlertCircle className="w-4 h-4 text-[#cf222e] shrink-0 mt-0.5" />
          <span className="text-[#1f2328]">{errorMsg}</span>
        </div>
      )}
    </>
  );
};

interface VerifyEmailPendingViewProps {
  email: string;
  onBackToSignIn: () => void;
}

/**
 * Displays a confirmation screen after local registration prompting the user to check their inbox.
 */
export const VerifyEmailPendingView: React.FC<VerifyEmailPendingViewProps> = ({
  email,
  onBackToSignIn,
}) => {
  const [resending, setResending] = useState(false);
  const [resent, setResent] = useState(false);

  const handleResend = async () => {
    setResending(true);
    try {
      await resendVerificationEmail(email);
      setResent(true);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to resend verification email.";
      toast.add({ title: "Resend failed", description: msg, variant: "destructive" });
    } finally {
      setResending(false);
    }
  };

  return (
    <>
      <div className="flex flex-col">
        <h1 className="m-0 text-[22px] leading-[1.25] font-semibold tracking-[-0.02em] text-[#1f2328]">
          Check your inbox
        </h1>
        <p className="mt-1 text-[#59636e]">
          We sent a verification link to <strong className="text-[#1f2328]">{email}</strong>.
        </p>
      </div>

      <div className="flex gap-[10px] items-start px-3 py-[10px] border border-[#0550ae] rounded-[8px] bg-[#ddf4ff] text-[13px]">
        <Mail className="w-4 h-4 text-[#0550ae] shrink-0 mt-0.5" />
        <span className="text-[#1f2328]">
          Click the link in the email to activate your account and sign in.
        </span>
      </div>

      {resent && (
        <div className="flex gap-[10px] items-start px-3 py-[10px] border border-[#1a7f37] rounded-[8px] bg-[#dafbe1] text-[13px]">
          <Check className="w-4 h-4 text-[#1a7f37] shrink-0 mt-0.5" />
          <span className="text-[#1f2328]">A new verification email has been sent.</span>
        </div>
      )}

      <button
        type="button"
        disabled={resending}
        onClick={handleResend}
        className="w-full h-[36px] px-[14px] inline-flex items-center justify-center border border-[#d1d9e0] rounded-[6px] bg-white text-[13px] font-medium text-[#1f2328] hover:bg-[#f6f8fa] disabled:opacity-60 cursor-pointer"
      >
        {resending ? "Sending…" : "Resend verification email"}
      </button>

      <button
        type="button"
        onClick={onBackToSignIn}
        className="w-full h-[36px] px-[14px] inline-flex items-center justify-center border border-[#1f2328] rounded-[6px] bg-[#1f2328] text-white text-[13px] font-medium hover:opacity-88 cursor-pointer"
      >
        Back to sign in
      </button>
    </>
  );
};
