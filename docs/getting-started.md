# Getting started

## Concepts

| Term | Meaning |
|---|---|
| **Instance** | One installation of the platform (your self-hosted server, or the hosted version). |
| **Workspace** | An isolated space inside an instance: its own agents, knowledge, keys, members and costs. Data never crosses workspaces. On a self-hosted instance, the organization created at setup is the main workspace. |
| **Agent** | A configured assistant: instructions, a model, tools, knowledge bases, skills, sub-agents, limits and policies. |
| **Run** | One answer of an agent to a message. It may take several steps: thinking, calling tools, delegating, then answering. |
| **Tool** | An action an agent can take: search the web, read a file, query a database, call an MCP server, and so on. |
| **Knowledge base** | Documents an agent can search (RAG). Spreadsheets become SQL tables. |
| **Sub-agent** | A specialised agent another agent can hand a self-contained task to. |
| **Skill** | Reusable instructions (and files) an agent loads only when a request needs them. |
| **Provider** | A model vendor (OpenAI, Anthropic, Gemini, Mistral, Groq, OpenRouter) or a local server (Ollama, vLLM). |

## Your first agent

1. **Sign in.** On a new self-hosted instance, the first page creates the administrator account
   and the organization, with the setup code printed by the installer. On the hosted version,
   create an account.
2. **Add a model key.** Open **Models**, choose a provider and paste your API key. It is stored
   encrypted. No key at hand? Google Gemini, Groq and OpenRouter have free tiers; on your own server
   you can use [Ollama](models.md#local-models).
3. **Create the agent.** Open **Agents**, then **Create Agent**:
   - **Name and description**: what it is for, for example "HR policy assistant".
   - **Instructions**: its role, tone, what it must and must not do, how to format answers.
   - **Model**: pick the provider and model you configured.
4. **Give it knowledge** (optional). In the agent's knowledge section, create a knowledge base and
   upload your documents (PDF, Markdown, ODT, CSV, Excel). Wait until they are indexed.
5. **Give it tools** (optional). Enable built-in tools such as web search, or connect an
   [MCP server](tools-and-mcp.md).
6. **Publish it.** **Save & publish** makes the first version live; until then the agent cannot be
   chatted with. Later saves stay in the draft until the next publish (see
   [versions](agents.md#versions)).
7. **Talk to it.** Open the **Playground**, select the agent and ask a question. You see its
   reasoning, each tool call and its result live, then the answer.
8. **Check what it cost.** **Logs & Traces** shows each model call with its tokens and cost;
   **Usage** sums it up per agent.

## Next steps

- Tighten what the agent may do: [governance policies](security.md#governance-policies).
- Let several people use it: [invite members](administration.md#members-and-invitations).
- Call it from your own systems: [API](api.md).
- Install it on your own server: [self-hosted](self-hosted.md).
