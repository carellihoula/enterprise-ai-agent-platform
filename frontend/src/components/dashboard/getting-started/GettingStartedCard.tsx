"use client";

import React, { useState } from "react";
import { Cpu, KeyRound, Mail, Rocket, UserPlus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { NavTabId } from "@/components/Sidebar";
import { SETTINGS_SUB_TAB_KEY, type SettingsSubTab } from "@/components/workspace";
import { useAuth } from "@/contexts/AuthContext";
import { type GettingStartedStepId, useGettingStarted } from "@/hooks/useGettingStarted";
import { useViewState } from "@/lib/viewStateStore";
import { ChecklistItem } from "./ChecklistItem";

interface StepCopy {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  actionLabel: string;
  tab: NavTabId;
  settingsTab?: SettingsSubTab;
}

const STEPS: Record<GettingStartedStepId, StepCopy> = {
  models: {
    icon: Cpu,
    title: "Connect a model provider",
    description: "Agents need at least one model: OpenAI, Anthropic, Azure, Mistral, Ollama...",
    actionLabel: "Open Models",
    tab: "models",
  },
  email: {
    icon: Mail,
    title: "Set up the email server",
    description: "Sends invitations and password resets. Without it, you copy the links by hand.",
    actionLabel: "Open Instance settings",
    tab: "settings",
    settingsTab: "instance",
  },
  sso: {
    icon: KeyRound,
    title: "Turn on single sign-on",
    description: "Let people sign in with Entra ID, Google, Okta or Keycloak.",
    actionLabel: "Open Instance settings",
    tab: "settings",
    settingsTab: "instance",
  },
  team: {
    icon: UserPlus,
    title: "Invite your team",
    description: "Add the people who will build and use agents.",
    actionLabel: "Open Members",
    tab: "settings",
    settingsTab: "members",
  },
};

/** Browser key of the dismissal: per user, so another administrator still sees the list. */
const dismissKey = (userId: string) => `getting-started-dismissed:${userId}`;

interface GettingStartedCardProps {
  onNavigate: (tab: NavTabId) => void;
}

/**
 * Checklist shown to the administrator of a new self-hosted instance: the settings that make it
 * usable, each opening the page where it is done. It hides itself once the required steps are
 * done, or when dismissed.
 */
export const GettingStartedCard: React.FC<GettingStartedCardProps> = ({ onNavigate }) => {
  const { user, deploymentMode } = useAuth();
  const isInstanceAdmin = deploymentMode === "self_hosted" && Boolean(user?.is_instance_admin);
  const { steps, isLoading } = useGettingStarted(isInstanceAdmin);
  const [, setSettingsTab] = useViewState<SettingsSubTab>(SETTINGS_SUB_TAB_KEY, "members");
  // [Preference] A browser-local choice, not server data: no query needed
  const [dismissed, setDismissed] = useState(
    () => typeof window !== "undefined" && !!user && localStorage.getItem(dismissKey(user.id)) === "1",
  );

  const requiredDone = steps.every((step) => step.done || step.optional);
  if (!isInstanceAdmin || !user || isLoading || dismissed || requiredDone) return null;

  const doneCount = steps.filter((step) => step.done).length;

  const dismiss = () => {
    localStorage.setItem(dismissKey(user.id), "1");
    setDismissed(true);
  };

  const open = (copy: StepCopy) => {
    if (copy.settingsTab) setSettingsTab(copy.settingsTab);
    onNavigate(copy.tab);
  };

  return (
    <section className="rounded-md border border-zinc-200 bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <Rocket className="h-4 w-4 text-zinc-500" />
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">Finish setting up your instance</h2>
            <p className="text-[12px] text-zinc-500">
              {doneCount} of {steps.length} done
            </p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={dismiss}
          className="h-7 w-7 p-0 text-zinc-400 hover:text-zinc-700"
          aria-label="Hide this checklist"
          title="Hide this checklist"
        >
          <X className="h-4 w-4" />
        </Button>
      </div>
      <ul className="mt-2 divide-y divide-zinc-100">
        {steps.map((step) => {
          const copy = STEPS[step.id];
          return (
            <ChecklistItem
              key={step.id}
              icon={copy.icon}
              title={copy.title}
              description={copy.description}
              done={step.done}
              optional={step.optional}
              actionLabel={copy.actionLabel}
              onAction={() => open(copy)}
            />
          );
        })}
      </ul>
    </section>
  );
};
