"use client";

import React, { useState } from "react";
import { AlertCircle, Loader2, Server } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { AuthShell } from "./AuthShell";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const MIN_PASSWORD = 12;

interface SetupFields {
  organizationName: string;
  fullName: string;
  email: string;
  password: string;
  confirm: string;
}

/**
 * Checks the setup form before it is sent.
 *
 * @param fields - Form values.
 * @returns The first problem found, or null when the form is valid.
 */
function validate(fields: SetupFields): string | null {
  if (!fields.organizationName.trim()) return "Enter the name of your organization.";
  if (!fields.fullName.trim()) return "Enter your name.";
  if (!EMAIL_RE.test(fields.email.trim())) return "Enter a valid email address.";
  if (fields.password.length < MIN_PASSWORD) {
    return `Use at least ${MIN_PASSWORD} characters for the administrator password.`;
  }
  if (fields.password !== fields.confirm) return "The two passwords do not match.";
  return null;
}

/**
 * First-run setup of a self-hosted instance: names the organization and creates the first
 * administrator, who is then signed in. Shown only while the instance has no account.
 */
export const SetupView: React.FC = () => {
  const { completeSetup } = useAuth();
  const [fields, setFields] = useState<SetupFields>({
    organizationName: "",
    fullName: "",
    email: "",
    password: "",
    confirm: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const update = (key: keyof SetupFields) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setFields((prev) => ({ ...prev, [key]: event.target.value }));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const problem = validate(fields);
    setError(problem);
    if (problem) return;
    setIsSubmitting(true);
    try {
      await completeSetup({
        organizationName: fields.organizationName.trim(),
        fullName: fields.fullName.trim(),
        email: fields.email.trim(),
        password: fields.password,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Setup failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthShell instanceLabel="self-hosted · first setup">
      <form
        onSubmit={submit}
        className="space-y-4"
        noValidate
      >
        <div className="space-y-1">
          <h1 className="flex items-center gap-2 text-lg font-semibold text-zinc-900">
            <Server className="h-4 w-4 text-zinc-500" />
            Set up your instance
          </h1>
          <p className="text-xs text-zinc-500">
            Name your organization and create the administrator account. You will invite your
            team afterwards.
          </p>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700" role="alert">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-1.5">
          <Label htmlFor="setup-org" className="text-xs">Organization name</Label>
          <Input id="setup-org" value={fields.organizationName} onChange={update("organizationName")} placeholder="Acme Corp" autoFocus />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="setup-name" className="text-xs">Your name</Label>
          <Input id="setup-name" value={fields.fullName} onChange={update("fullName")} autoComplete="name" />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="setup-email" className="text-xs">Administrator email</Label>
          <Input id="setup-email" type="email" value={fields.email} onChange={update("email")} autoComplete="email" />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="setup-password" className="text-xs">Password</Label>
          <Input id="setup-password" type="password" value={fields.password} onChange={update("password")} autoComplete="new-password" />
          <p className="text-[11px] text-zinc-500">At least {MIN_PASSWORD} characters.</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="setup-confirm" className="text-xs">Confirm password</Label>
          <Input id="setup-confirm" type="password" value={fields.confirm} onChange={update("confirm")} autoComplete="new-password" />
        </div>

        <Button type="submit" className="w-full gap-2" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
          Create administrator
        </Button>
      </form>
    </AuthShell>
  );
};
