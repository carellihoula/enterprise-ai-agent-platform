# Sub-agents and skills

Two ways to keep agents focused: hand a task to a specialist (**sub-agent**), or load specialist
know-how only when needed (**skill**).

## Sub-agents

A sub-agent is an agent that only other agents call. Create it in **Sub-agents** with:

- a **name and description**: the calling agent decides from them when to delegate;
- **instructions**, a **model** and **tools**, like any agent;
- **limits**: steps per task (default 8, up to 25) and time per task (default 180 s, up to 600 s);
- an **output format**: how its final result must be shaped, for example "a table with columns
  supplier, amount, due date".

Then attach it to a chat agent. The chat agent gets a `delegate_task` tool listing its sub-agents.

How a delegation runs:

1. The chat agent writes a **self-contained task**. The sub-agent does not see the conversation,
   only its own instructions and this task, which keeps its context small and its work focused.
2. The sub-agent runs its own loop with its own tools and limits. Its steps are shown live, nested
   under the delegation in the conversation.
3. Only its **final result** goes back to the chat agent.

Several delegations in the same step **run in parallel**. If the user stops the run, running
sub-agents are stopped too.

Good uses: a "contract analyst" with access to the legal knowledge base, a "data analyst" with SQL
tools, a "researcher" with web search, each with tight limits.

## Skills

A skill is a reusable package of instructions, written as a `SKILL.md` file with optional extra
files (templates, checklists, examples). Create skills in **Skills** and attach them to agents.

The agent only sees each skill's **name and description** in its prompt. When a request matches,
it calls `load_skill` to read the full instructions, and `read_skill_resource` for one of the
skill's files. A skill can be long and detailed without slowing down every other request.

Example: [meeting minutes](examples/skills/meeting-minutes.md).

Good uses: house style for reports, a procedure to qualify a support ticket, a checklist for
reviewing an invoice.

## Which one to use

| You need | Use |
|---|---|
| Different tools or a different model for part of the work | Sub-agent |
| A long task that would clutter the main conversation | Sub-agent |
| Work that can run in parallel | Sub-agents |
| The same agent to follow a procedure or a format sometimes | Skill |
