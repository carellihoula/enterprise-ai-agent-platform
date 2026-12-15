# Workflows

A workflow passes a text through several agents. Each step receives the answers of the steps
linked into it, and the answers linked into **Result** form the result. A step can feed
several steps, which then run **in parallel**, and several steps can feed one step, which waits
for all of them and receives all their answers. For example: one agent summarizes a request,
two agents list its pros and its cons at the same time, a last agent writes a recommendation
from both lists.

This is version 1, run on demand. Conditions, approval steps, schedules and webhook triggers
will come later.

## Build a workflow

1. Open **Workflows** and click **New workflow**. It starts with a **Start** linked to a
   **Result**.
2. Click **Add agent step**. With a node selected, the new step is linked after it, beside its
   other next steps; with nothing selected, it is a free step to link by hand.
3. Click the step, then choose its **agent** and write its **instructions** in the side panel.
4. Link nodes freely: drag from a node's bottom dot to another node's top dot. Select a link and
   click its cross (or press Delete) to remove it. **Tidy up** arranges the nodes in rows, with
   parallel steps side by side.
5. Click **Save**.

Links that would loop back to an earlier step are refused. Before a run, every step must be on
a path from Start to Result. **Remove this step** links the nodes that fed the step to the
nodes it fed.

Steps are numbered so that each step comes after the steps it depends on; parallel steps are
numbered top to bottom, then left to right. A step fed by several steps shows a **Merges**
badge.

### Step instructions

The instructions are the message the step's agent receives. They can use these variables:

| Variable | Value |
|---|---|
| `{{input}}` | The text the workflow was run with |
| `{{previous}}` | The answers of the steps linked into this one (the input, after Start). Several answers come one after the other, each under a `### Step N: agent name` heading |
| `{{step_N}}` | The answer of step N, for example `{{step_1}}`, once that step has answered |

Empty instructions pass on what the step receives as is.

## Run a workflow

Open the **Run** tab, paste the input and click **Run workflow** (or **Save and run** when there
are unsaved changes). A step starts as soon as all the steps linked into it have answered, so
independent branches run at the same time. Each step shows on the canvas and in the panel as
it runs. Open a step to
see what it received and answered. The **History** keeps the last 20 runs.

**Stop** ends the run once the steps in progress finish; the next steps are skipped. A failed
step stops the run: no new step starts, the steps already running finish, and the rest are
skipped.

## What a run can do

- Each step runs the **published version** of its agent, with its model, tools, knowledge,
  skills, sub-agents and run limits, and with no conversation history. Publish an agent before
  using it in a workflow.
- Tools run for real (there is no evaluation sandbox). Nobody watches a background run, so tools
  that need an approval are refused rather than left waiting.
- A run uses the access of the person who started it: every step's agent must be shared with
  them.
- Model calls appear in **Logs & Traces** and **Usage** with the kind `workflow`.
- Only one run of a workflow can be in progress at a time. A server restart ends the runs in
  progress; they are marked failed.

## Access

Workflows are shared by the whole workspace. Builders, admins and owners create and edit them;
anyone allowed to chat can run them through the API. Creating, editing, deleting and running a
workflow are recorded in the audit log.

## API

| Method and path | Purpose |
|---|---|
| `GET /api/v1/workflows` | List workflows |
| `POST /api/v1/workflows` | Create one (`name`, `description`, optional `graph`) |
| `GET /api/v1/workflows/{id}` | Workflow with its graph and the issues that block a run |
| `PUT /api/v1/workflows/{id}` | Change its name, description or graph |
| `DELETE /api/v1/workflows/{id}` | Delete it and its runs |
| `POST /api/v1/workflows/{id}/runs` | Start a run (`input`); answers `202` with the queued run |
| `GET /api/v1/workflows/{id}/runs` | Last 20 runs |
| `GET /api/v1/workflows/{id}/runs/{run_id}` | A run with each step's input, output and status |
| `POST /api/v1/workflows/{id}/runs/{run_id}/cancel` | Stop a run |
