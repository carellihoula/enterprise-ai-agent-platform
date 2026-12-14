/**
 * Domain types for chat conversations and dynamic model provider configuration.
 */

export interface ToolExecutionBadge {
  id?: string;
  type?: "think" | "tool";
  name: string;
  /** `preparing` while the model is still writing the tool call. */
  status: "preparing" | "running" | "done" | "error";
  latencyMs?: number;
  arguments?: Record<string, unknown>;
  output?: string;
  text?: string;
  /** Tool call id from the stream; tells parallel calls of the same tool apart. */
  callId?: string;
  /** Steps of a sub-agent run, nested under its delegation step. */
  children?: ToolExecutionBadge[];
  /** Answer text a sub-agent is writing, shown live in its step. */
  liveText?: string;
}

export interface PendingApproval {
  approvalId: string;
  toolName: string;
  arguments?: Record<string, unknown>;
  reason?: string;
}

export interface ChatAttachment {
  id: string;
  session_id?: string | null;
  message_id?: string | null;
  filename: string;
  mime_type: string;
  size_bytes: number;
  is_image: boolean;
  is_pdf: boolean;
  created_at?: string;
}

export interface Message {
  id?: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at?: string;
  attachments?: ChatAttachment[];
  toolCalls?: ToolExecutionBadge[];
  trace_steps?: ToolExecutionBadge[];
}

export interface Session {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  /** Agent the conversation belongs to; it never changes once set. */
  agent_id?: string | null;
  /** @deprecated Legacy name of `agent_id`. */
  assistant_id?: string | null;
  messages?: Message[];
}

export interface ModelConfigState {
  providerId: string;
  modelName: string;
  temperature: number;
  maxTokens?: number;
  enableReasoning?: boolean;
  reasoningEffort?: "low" | "medium" | "high";
  systemPrompt?: string;
  baseUrl?: string;
  apiKey?: string;
  availableModels?: string[];
}

export interface ProviderPreset {
  id: string;
  name: string;
  defaultModel: string;
  suggestedModels: string[];
}

export const PRESET_PROVIDERS: ProviderPreset[] = [
  {
    id: "gemini",
    name: "Google Gemini",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "openai",
    name: "OpenAI (GPT)",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "anthropic",
    name: "Anthropic Claude",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "mistral",
    name: "Mistral AI",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "groq",
    name: "Groq",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "openrouter",
    name: "OpenRouter",
    defaultModel: "",
    suggestedModels: [],
  },
  {
    id: "custom",
    name: "Custom / Local LLM",
    defaultModel: "",
    suggestedModels: [],
  },
];
