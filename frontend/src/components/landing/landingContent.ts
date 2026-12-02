/**
 * Copy and structured content of the public landing page.
 *
 * Every claim here maps to a capability that exists in the platform today; roadmap items
 * are explicitly flagged so the page never over-promises. The tone is deliberately plain:
 * concrete statements, no hype vocabulary.
 */

import type { LucideIcon } from "lucide-react";
import {
  Building2,
  Cloud,
  FileSearch,
  Fingerprint,
  Gavel,
  Headset,
  KeyRound,
  Lock,
  Network,
  ScrollText,
  Server,
  Sparkles,
  Users,
  Workflow,
} from "lucide-react";

export const BRAND_NAME = "Enterprise AI Agent Platform";
export const BRAND_SHORT = "Agent Platform";
// [Self-Host] Public repository used in the quick start; change it if the repository moves
export const REPOSITORY_URL = "https://github.com/carellihoula/enterprise-ai-agent-platform.git";

export interface NavLink {
  label: string;
  href: string;
}

export const NAV_LINKS: NavLink[] = [
  { label: "Quick start", href: "#quick-start" },
  { label: "Product", href: "#product" },
  { label: "Use cases", href: "#use-cases" },
  { label: "Security", href: "#security" },
  { label: "Pricing", href: "#pricing" },
  { label: "FAQ", href: "#faq" },
];

export interface Capability {
  title: string;
  description: string;
}

export const CAPABILITIES: Capability[] = [
  {
    title: "Any model, per agent",
    description:
      "OpenAI, Anthropic, Gemini, Mistral, Groq, OpenRouter, or a private OpenAI-compatible endpoint. Each agent picks its own.",
  },
  {
    title: "Real tools",
    description:
      "Web search, web pages, PDFs, spreadsheets and JSON built in. Anything else through MCP servers over stdio, HTTP or SSE.",
  },
  {
    title: "A human in the loop",
    description:
      "Mark tools as sensitive and the agent stops to ask. Someone approves or rejects it, right in the chat.",
  },
  {
    title: "Policies that hold",
    description:
      "Allow or deny tools by pattern, redact personal data before it reaches a model, and scan tool output for prompt injection.",
  },
  {
    title: "Memory that lasts",
    description:
      "Long chats stay coherent with a rolling summary. Facts, past events and procedures carry over to the next conversation.",
  },
  {
    title: "Costs you can explain",
    description:
      "Every call is logged with tokens, latency and cost. Break it down by model, agent, person or team, and follow any turn step by step.",
  },
];

export interface QuickStartTab {
  id: string;
  label: string;
  intro: string;
  lines: string[];
  note: string;
}

export const QUICK_START: QuickStartTab[] = [
  {
    id: "cloud",
    label: "Cloud",
    intro: "Create a workspace, add a model key, build an agent.",
    lines: [
      "1. Create a free account",
      "2. Models  →  add your provider key",
      "3. Agents  →  New agent, pick tools and policies",
      "4. Playground  →  talk to it, approve what it asks",
    ],
    note: "No credit card. You pay your model provider directly.",
  },
  {
    id: "self-host",
    label: "Self-host",
    intro: "Run the full stack on your own machine or server with Docker.",
    lines: [
      `$ git clone ${REPOSITORY_URL}`,
      "$ cd enterprise-ai-agent-platform",
      "$ cp .env.example .env",
      "$ docker compose up -d",
      "  → app  http://localhost:3000",
      "  → api  http://localhost:8000",
    ],
    note: "PostgreSQL, Redis and S3-compatible storage are included in the compose file.",
  },
  {
    id: "api",
    label: "API",
    intro: "Call any agent from your own code with a workspace API key.",
    lines: [
      "$ curl https://your-instance/api/v1/chat \\",
      '    -H "Authorization: Bearer sk-plat-…" \\',
      '    -H "Content-Type: application/json" \\',
      "    -d '{",
      '      "agent_id": "support-agent-id",',
      '      "messages": [{ "role": "user", "content": "Where is order 48213?" }]',
      "    }'",
    ],
    note: "Calls made with an API key are traced and costed like any other.",
  },
];

export const SECURITY_ITEMS: { icon: LucideIcon; title: string; description: string }[] = [
  {
    icon: Users,
    title: "Roles",
    description: "Owner, admin, builder, member and viewer, each with its own permissions.",
  },
  {
    icon: Fingerprint,
    title: "Single sign-on",
    description: "Google, GitHub, Microsoft Entra ID or any OIDC provider. SSO-only mode if you want it.",
  },
  {
    icon: Lock,
    title: "Sessions",
    description: "Argon2id password hashing, HttpOnly cookies, refresh-token rotation with reuse detection.",
  },
  {
    icon: FileSearch,
    title: "Data-loss prevention",
    description: "Personal data is redacted from prompts and tool output before a model sees it.",
  },
  {
    icon: ScrollText,
    title: "Audit log",
    description: "Membership, key, provider and price changes are recorded per workspace.",
  },
  {
    icon: KeyRound,
    title: "API keys",
    description: "Workspace keys for integrations. Revocable any time, attributed in usage.",
  },
];

export interface UseCase {
  id: string;
  label: string;
  icon: LucideIcon;
  headline: string;
  prompt: string;
  tools: string[];
  outcome: string;
}

export const USE_CASES: UseCase[] = [
  {
    id: "support",
    label: "Support",
    icon: Headset,
    headline: "Answers grounded in your order system, refunds signed off by a person.",
    prompt: "A customer says order 48213 was charged twice. What happened?",
    tools: ["orders (MCP)", "web_search", "refund → approval"],
    outcome: "Finds the duplicate capture, drafts the reply, waits for a human to approve the refund.",
  },
  {
    id: "hr",
    label: "HR",
    icon: Users,
    headline: "The same answer to the same policy question, every time.",
    prompt: "How many remote days do I get after my probation period?",
    tools: ["policy documents", "long-term memory"],
    outcome: "Quotes the current policy and remembers the employee's context next time.",
  },
  {
    id: "legal",
    label: "Legal",
    icon: Gavel,
    headline: "Contract review where every step can be checked afterwards.",
    prompt: "Compare this NDA with our template and list the risky clauses.",
    tools: ["extract_pdf_text", "DLP redaction"],
    outcome: "Lists deviations clause by clause; names and amounts stay redacted.",
  },
  {
    id: "sales",
    label: "Sales",
    icon: Building2,
    headline: "A one-page brief before every call, without the tab juggling.",
    prompt: "Brief me on Acme Corp before tomorrow's renewal call.",
    tools: ["crm (MCP)", "web_search", "parse_csv_excel"],
    outcome: "Combines CRM history, recent news and usage numbers into one page.",
  },
  {
    id: "it",
    label: "IT",
    icon: Server,
    headline: "Requests turned into proper tickets, with writes gated.",
    prompt: "Read this feature request and open a Jira ticket if it is complete.",
    tools: ["jira (MCP)", "github (MCP)", "write → approval"],
    outcome: "Points out what is missing, then files the ticket once someone approves.",
  },
];

export interface DeploymentOption {
  icon: LucideIcon;
  title: string;
  description: string;
  points: string[];
}

export const DEPLOYMENT_OPTIONS: DeploymentOption[] = [
  {
    icon: Cloud,
    title: "Hosted",
    description: "We run it. You keep your model keys and your data boundaries.",
    points: ["Personal and team workspaces", "Your own provider keys", "Usage and cost dashboard"],
  },
  {
    icon: Server,
    title: "Self-hosted",
    description: "The whole platform inside your network, on your hardware.",
    points: [
      "Docker Compose: PostgreSQL, Redis, S3-compatible storage",
      "Local models through any OpenAI-compatible endpoint",
      "OpenTelemetry export to Langfuse, Phoenix or Jaeger",
    ],
  },
];

export const ROADMAP: { icon: LucideIcon; title: string; description: string }[] = [
  {
    icon: Network,
    title: "Knowledge bases",
    description: "Managed RAG, or your existing Vertex AI Search, Azure AI Search or Elasticsearch.",
  },
  {
    icon: Workflow,
    title: "Workflows",
    description: "Chain agents and sub-agents into multi-step pipelines you can review.",
  },
  {
    icon: Sparkles,
    title: "Describe-to-build",
    description: "Write what the agent should do in plain language and get an editable config.",
  },
];

export interface PricingPlan {
  name: string;
  price: string;
  cadence: string;
  description: string;
  features: string[];
  cta: string;
  highlighted?: boolean;
}

export const PRICING_PLANS: PricingPlan[] = [
  {
    name: "Personal",
    price: "Free",
    cadence: "one person, one workspace",
    description: "Build and run your own agents.",
    features: ["Unlimited agents", "Every provider and MCP server", "Usage and cost dashboard"],
    cta: "Start for free",
  },
  {
    name: "Team",
    price: "On request",
    cadence: "priced per workspace",
    description: "Build agents together and share them.",
    features: [
      "Everything in Personal",
      "Members, roles and groups",
      "Usage per person and per team",
      "Agent sharing and audit log",
    ],
    cta: "Create a team workspace",
    highlighted: true,
  },
  {
    name: "Enterprise",
    price: "Custom",
    cadence: "hosted or self-hosted",
    description: "For strict security and compliance requirements.",
    features: [
      "Everything in Team",
      "SSO with your identity provider",
      "Self-hosted deployment",
      "OpenTelemetry export, direct support",
    ],
    cta: "Talk to us",
  },
];

export interface Faq {
  question: string;
  answer: string;
}

export const FAQS: Faq[] = [
  {
    question: "Do I have to use a specific model provider?",
    answer:
      "No. A workspace connects whichever providers it wants, including private gateways and local models behind an OpenAI-compatible endpoint. Each agent picks its model.",
  },
  {
    question: "Where does my data live?",
    answer:
      "Conversations and files are isolated per workspace and per user. Self-hosted, everything stays in your own database and object storage.",
  },
  {
    question: "Can agents change things in our tools?",
    answer:
      "Yes, through built-in tools and MCP servers. Policies decide which tools an agent may call, and the sensitive ones wait for a person to approve.",
  },
  {
    question: "How do we keep costs under control?",
    answer:
      "Every model call is logged with tokens, latency and cost, using the prices your workspace sets. Break it down by model, agent, person or team.",
  },
  {
    question: "Can we plug in our own observability stack?",
    answer:
      "Yes. Traces follow the OpenTelemetry GenAI conventions and export over OTLP to Langfuse, Arize Phoenix, Jaeger or any collector.",
  },
  {
    question: "Is there a free plan?",
    answer: "Yes. Personal workspaces are free. Create an account, add a model key, and start.",
  },
];

export const FOOTER_COLUMNS: { title: string; links: NavLink[] }[] = [
  {
    title: "Product",
    links: [
      { label: "Quick start", href: "#quick-start" },
      { label: "Product", href: "#product" },
      { label: "Use cases", href: "#use-cases" },
      { label: "Pricing", href: "#pricing" },
    ],
  },
  {
    title: "Trust",
    links: [
      { label: "Security", href: "#security" },
      { label: "Deployment", href: "#deployment" },
      { label: "FAQ", href: "#faq" },
    ],
  },
];
