# Agents

An agent is a configured assistant. You set it up in **Agents**; nobody writes code.

## Identity and behavior

| Setting | What it does |
|---|---|
| **Name, description, avatar** | How people find it. The description also tells other agents what a sub-agent is for. |
| **Instructions** | The system prompt: role, tone, rules, answer format, what to refuse. The most important setting. |
| **Model** | Provider and model (see [models](models.md)). |
| **Temperature** | Lower for factual or procedural work, higher for creative writing. |
| **Max tokens** | Cap on the length of one answer. |
| **Reasoning** | For models that can think before answering: on or off, and the effort (`low`, `medium`, `high`). The reasoning is shown live, apart from the answer. |

### Writing good instructions

- Say **who the agent serves and for what**: "You answer employees' questions about HR policies."
- Say **where facts must come from**: "Answer only from the knowledge base; if it is not there, say
  so and point to the HR team."
- Say **what it must never do**: "Never give legal advice. Never share personal data about another
  employee."
- Give **the format**: "Short answers, with the policy name and page as source."

## What the agent can use

- **Tools**: built-in tools and MCP servers ([tools and MCP](tools-and-mcp.md)).
- **Knowledge bases**: documents it searches before answering ([knowledge](knowledge.md)).
- **Skills**: reusable instructions loaded on demand ([sub-agents and skills](subagents-and-skills.md)).
- **Sub-agents**: specialised agents it can delegate tasks to.
- **Memory**: a working memory of the conversation, compacted when long, and a long-term memory
  of facts worth keeping across conversations.

The agent receives only the **names and descriptions** of its skills and sub-agents; it loads a
skill's full instructions, or starts a sub-agent, only when a request needs it. This keeps
prompts small and fast.

## Run limits

Every run of a chat agent is bounded:

| Limit | Default | Range |
|---|---|---|
| **Steps** (tool-calling rounds) | 20 | 1–50 |
| **Tokens** for the whole run | no limit | 1,000–10,000,000 |
| **Time** | 600 s | 30–3,600 s |

When a limit is reached, the agent stops calling tools and writes its answer from what it has
gathered, saying what it could not finish. See [agent runtime](harness.md#budgets).

## Governance policies

Policies decide what the agent may do without asking. They are detailed in
[security](security.md#governance-policies): blocked and allowed tools, tools that always need
approval, read-only SQL, approval of high-impact actions, the guard against data being sent out
after reading untrusted content (on by default), and redaction of sensitive data.

## Sharing

| Visibility | Who can use the agent |
|---|---|
| `private` | Its creator. |
| `groups` | Members of the selected groups. |
| `workspace_public` | Everyone in the workspace. |

Editing an agent needs the **builder** role or above (see [roles](administration.md#roles)).

## Versions

An agent is an editable **draft** until you publish it. **Save & publish** freezes the draft into
an immutable version (v1, v2, …) and serves it to chat users at once. Later saves only change the
draft: users keep the live version until the next publish.

A version freezes everything that changes how the agent behaves: instructions, model and its
settings, tools, knowledge sources, policies, run limits, the **content** of its skills, and its
sub-agents, each **pinned to one of its own versions** (a sub-agent that was never published gets
its first version at the same time). Credentials, avatar and sharing are not versioned: rotating
an API key or sharing an agent never needs a release. Knowledge base documents are data, not
configuration: they keep evolving under every version.

The **Versions** tab of the editor lists every version with its author, release note, usage
(conversations, runs, failures and cost of the agent's own model calls) and content hash, and
offers:

| Operation | Effect |
|---|---|
| **Make live** | Serves an older version again (rollback), or a newer one after a rollback. The draft is not touched. |
| **Restore to draft** | Copies a version into the draft to rework it. Users keep the live version. |
| **Discard draft changes** | Puts the live version back into the draft. |
| **Compare** | Shows the changed settings and the instructions line by line, between any two versions or a version and the draft. |

The **Playground** and the API only serve the live version: an agent that was never published
cannot be chatted with yet, and the Playground says so. To try unpublished changes, run an
[evaluation](evaluations.md) on the draft. Runs, conversations and model calls record the version
that produced them, so [Logs & Traces](observability.md) can tell which version gave an answer.

Every version has a UUID, used by runs and the API, and a number for people. The API accepts
both (`/agents/{id}/versions/3` or `/agents/{id}/versions/{uuid}`).

## Kinds of agents

- **Chat agents** talk to people in the Playground and through the [API](api.md).
- **Sub-agents** are only called by other agents, with a self-contained task. They have their own,
  tighter limits and an expected output format. See [sub-agents](subagents-and-skills.md#sub-agents).

## Testing an agent

Before publishing, check the draft with an [evaluation](evaluations.md). Once it is published,
use the **Playground**: you see each step live (reasoning, tool calls with their arguments and
results, delegations, the task list) and the final answer. A conversation keeps the agent it
started with; picking another agent opens a new conversation. Any past question can be edited
(the conversation then continues from its new answer), and **See what the agent receives** opens
the context panel: what each turn sent to the model (instructions, skills, sub-agents, tools,
memories, summary, history), with token counts and the room left before older messages are
summarized. **Logs & Traces** keeps every run with
its model calls, tokens, latency and cost, to understand a wrong answer after the fact.
