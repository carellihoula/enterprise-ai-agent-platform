import React from "react";
import { cn } from "@/lib/utils";
import { Em, LandingSection, MonoLabel } from "./LandingPrimitives";
import { MemoryMock } from "./mocks/MemoryMock";
import { ObservabilityMock } from "./mocks/ObservabilityMock";
import { ToolsMock } from "./mocks/ToolsMock";

interface Feature {
  label: string;
  title: string;
  body: string;
  details: string[];
  visual: React.ReactNode;
}

const FEATURES: Feature[] = [
  {
    label: "Tools",
    title: "Let it act. Decide where it has to ask.",
    body: "Each tool gets a policy. Reading a web page is fine. Opening a ticket asks first. Deleting a branch is off the table.",
    details: ["Patterns like jira.create_* or *.delete_*", "MCP servers tested from the UI", "Approvals happen inline, in the chat"],
    visual: <ToolsMock />,
  },
  {
    label: "Memory",
    title: "It remembers what it should, and only that.",
    body: "Long conversations are summarised as they grow, within a token budget. What matters beyond one chat is kept as reviewable facts, scoped to the agent.",
    details: ["Rolling summary per conversation", "Semantic, episodic, procedural facts", "Scoped per agent"],
    visual: <MemoryMock />,
  },
  {
    label: "Costs",
    title: "The bill, line by line.",
    body: "Tokens, latency and cost for every model call, priced with the rates you set. Open any turn to see where the time went.",
    details: ["By model, agent, person or team", "Your own price list, per 1K or 1M tokens", "OpenTelemetry export"],
    visual: <ObservabilityMock />,
  },
];

/**
 * Three concrete product areas, each paired with an in-product illustration.
 */
export const FeatureShowcase: React.FC = () => (
  <LandingSection
    label="In practice"
    title={
      <>
        Controls you can <Em>explain</Em> to your security team.
      </>
    }
  >
    <div className="divide-y divide-(--lp-border) border-y border-(--lp-border)">
      {FEATURES.map((feature, index) => (
        <div key={feature.label} className="grid items-center gap-10 py-14 lg:grid-cols-2 lg:gap-16">
          <div className={cn(index % 2 === 1 && "lg:order-2")}>
            <MonoLabel>{`${String(index + 1).padStart(2, "0")} · ${feature.label}`}</MonoLabel>
            <h3 className="mt-3 text-2xl font-semibold tracking-tight text-balance sm:text-[28px]">
              {feature.title}
            </h3>
            <p className="mt-4 text-[15px] leading-relaxed text-(--lp-muted)">{feature.body}</p>
            <ul className="mt-6 space-y-2 font-mono text-[12.5px] text-(--lp-muted)">
              {feature.details.map((detail) => (
                <li key={detail} className="flex gap-2">
                  <span className="text-(--lp-accent)">→</span>
                  {detail}
                </li>
              ))}
            </ul>
          </div>
          <div className={cn("min-w-0", index % 2 === 1 && "lg:order-1")}>{feature.visual}</div>
        </div>
      ))}
    </div>
  </LandingSection>
);
