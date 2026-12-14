import React from "react";
import {
  Bot,
  FileText,
  Lightbulb,
  ListChecks,
  MessageSquare,
  ShieldCheck,
  TableProperties,
  Workflow,
  Zap,
} from "lucide-react";
import { useNavAccess } from "@/hooks/useNavAccess";

interface PromptSuggestion {
  title: string;
  subtitle: string;
  prompt: string;
  icon: React.ComponentType<{ className?: string }>;
}

/** Technical prompts that let builders stress-test rendering, reasoning and code output. */
export const PROMPT_SUGGESTIONS: PromptSuggestion[] = [
  {
    title: "Compare Vector DBs",
    subtitle: "Render a benchmark table of pgvector vs Milvus vs Pinecone",
    prompt:
      "Compare pgvector, Milvus, Qdrant, and Pinecone in a detailed Markdown table with columns: Provider, Architecture, Latency, Self-hosted support, and Best use case.",
    icon: TableProperties,
  },
  {
    title: "SOC2 & VPC Security",
    subtitle: "Audit compliance requirements for enterprise AI workloads",
    prompt:
      "Provide a structured SOC2 & ISO-27001 compliance checklist for deploying self-hosted LLMs and RAG pipelines in a corporate VPC.",
    icon: ShieldCheck,
  },
  {
    title: "Multi-Agent Workflow",
    subtitle: "Design an orchestrator pattern with Researcher and Reviewer",
    prompt:
      "Design a multi-agent orchestration architecture for automated code review, with role breakdown, message protocols, and fallback strategies.",
    icon: Workflow,
  },
  {
    title: "Streaming API Client",
    subtitle: "Generate a Python async client for streaming completions",
    prompt:
      "Write a Python FastAPI service that proxies LangChain streaming responses using Server-Sent Events (SSE) with error handling.",
    icon: Zap,
  },
];

/** Everyday prompts that work with any agent, for people who use agents rather than build them. */
// [UX] A click sends the prompt at once, so every prompt must be a complete question on its own
const MEMBER_SUGGESTIONS: PromptSuggestion[] = [
  {
    title: "What can you do?",
    subtitle: "Learn what this agent can help you with",
    prompt: "What can you help me with? Give me a few concrete examples.",
    icon: Lightbulb,
  },
  {
    title: "Show me an example",
    subtitle: "See a typical question and its answer",
    prompt: "Show me an example of a question I could ask you, then answer it.",
    icon: MessageSquare,
  },
  {
    title: "Ask better questions",
    subtitle: "Get the most useful answers",
    prompt: "How should I phrase my questions to get the most useful answers from you?",
    icon: ListChecks,
  },
  {
    title: "What should I share?",
    subtitle: "Information or files that help you answer",
    prompt: "What information or files should I share with you so you can help me well?",
    icon: FileText,
  },
];

interface PromptSuggestionsGridProps {
  onSelectPrompt: (promptText: string) => void;
  agentName?: string;
  agentDescription?: string | null;
}

/**
 * Empty-state welcome of a conversation. Builders get technical test prompts; members get the
 * agent's purpose and everyday prompts, since they chat with agents instead of testing them.
 */
export const PromptSuggestionsGrid: React.FC<PromptSuggestionsGridProps> = ({
  onSelectPrompt,
  agentName,
  agentDescription,
}) => {
  const { canBuild } = useNavAccess();
  const suggestions = canBuild ? PROMPT_SUGGESTIONS : MEMBER_SUGGESTIONS;
  const title = canBuild || !agentName ? "What can I help with today?" : `Ask ${agentName} anything`;
  const subtitle = canBuild
    ? "Test multi-turn agent interactions, compare complex schemas, render structured markdown tables, and review code."
    : agentDescription?.trim() || "Type your question below, or start from one of these ideas.";

  return (
    <div className="flex flex-col items-center justify-center min-h-[75%] text-center max-w-3xl mx-auto space-y-8 p-6">
      <div className="space-y-3">
        <div className="inline-flex p-2.5 bg-zinc-100 border border-zinc-200 rounded-xl text-zinc-900 shadow-none">
          <Bot className="w-6 h-6 text-zinc-900" />
        </div>
        <h2 className="text-xl font-semibold text-zinc-900 tracking-tight">{title}</h2>
        <p className="text-xs text-zinc-500 leading-relaxed max-w-md mx-auto">{subtitle}</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full text-left">
        {suggestions.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.title}
              type="button"
              onClick={() => onSelectPrompt(item.prompt)}
              className="p-3 rounded-lg border border-zinc-200 bg-white hover:bg-zinc-50 hover:border-zinc-300 transition-colors group flex flex-col justify-between"
            >
              <div className="flex items-center justify-between w-full mb-1">
                <span className="text-xs font-medium text-zinc-900 group-hover:text-zinc-950 transition-colors">
                  {item.title}
                </span>
                <Icon className="w-3.5 h-3.5 text-zinc-400 group-hover:text-zinc-700 transition-colors" />
              </div>
              <span className="text-[12px] text-zinc-500 line-clamp-2">{item.subtitle}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
};
