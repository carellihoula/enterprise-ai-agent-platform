# Evaluations

Evaluations test an agent on a fixed list of questions before you publish it, so a change to its
instructions, model, tools or sub-agents does not silently break what used to work.

They are not the harness evaluations in `tests/evals/`, which developers run to test the platform
itself (see [agent runtime](harness.md#evaluations)). Evaluations here are for people who build
agents, in the app.

## Datasets

A **dataset** (or golden dataset) belongs to one agent. It holds **cases**: a question, an
optional expected answer, tags, and checks specific to that case:

- text the answer must or must not contain;
- tools that must be called, or must never be called;
- sub-agents that must receive a task;
- a maximum number of steps.

Add cases by hand, import a file, or click the flask icon under an answer in the **Playground**
to save the exchange as a case, with the answer as the expected answer.

Import accepts CSV with an `input` column, or JSON Lines with one case per line. Other fields:
`expected_output`, `tags`, `must_contain`, `must_not_contain`, `expected_tools`,
`forbidden_tools`, `expected_subagents`, `max_steps`. In CSV, separate list items with `|`.

```jsonl
{"input": "What is our refund window?", "expected_output": "30 days", "must_contain": ["30 days"], "expected_tools": ["search_knowledge"]}
```

## Criteria

Criteria apply to every case of a dataset. There are three families:

| Family | Criteria |
|---|---|
| Answer | contains text, does not contain text, matches a pattern, valid JSON, cites at least N links, maximum length |
| Trajectory | maximum steps, no failed tool, maximum cost, maximum duration |
| LLM judge | rubric (a yes/no question), matches the expected answer, grounded in the retrieved knowledge |

Rules are checked in code, so they are free and deterministic. Judge criteria ask a model,
chosen per dataset in **Settings**; a model stronger than the agent's judges more reliably. Every
verdict comes with its reason.

The **trajectory** is what the agent did to answer: each tool call, its result, and the work of
the sub-agents it delegated to. Steps count the agent's own tool calls; the task list is not a
step, and work done inside sub-agents is counted apart. A case passes **first try** when it
passes with no failed tool and without hitting a run limit.

## Runs

**Run** evaluates the dataset on the **draft** or on a published version. Each case runs as a
real conversation with the same instructions, tools, knowledge, skills and sub-agents as in
chat, but without history or memory. Runs execute in the background: you can leave the page,
follow the progress and stop a run.

- **Attempts per case**: agents are not deterministic. With several attempts, a case passes
  when most of its attempts pass.
- **Cost**: the run shows the cost of the agent and of the judge. After a first run, the launch
  dialog estimates the next one; a cap stops the run when it is reached.
- **Tools that change data are refused by default.** Only read-only tools run; the others (send,
  write, delete, and MCP tools not marked read-only) are refused and reported in the
  trajectory. Allow them per dataset only with test accounts. Tools that need a human approval
  are always refused during evaluations, since nobody is there to approve.

Evaluation traffic is tagged as such: in **Usage** it appears as the kinds *Evaluation* and
*Evaluation judge*, and it is left out of the usage figures of each version.

## Regressions

A run is compared with the latest finished run of the **live version** on the same dataset
content. A **regression** is a case that passed most attempts before and fails most of them now.
**Compare** shows both answers side by side, regressions first. If the dataset changed between
two runs, the comparison says so, since some differences then come from edited cases.

Before publishing, the **Publish** dialog and the agent's **Evaluations** tab say whether the
current draft was evaluated and whether it regresses. Publishing is never blocked.

## Permissions

Anyone who can see an agent can see its datasets and results. Creating or changing datasets
and launching runs needs the right to edit the agent (workspace admins and its creator).

## Not yet available

- Side-by-side judging of two versions by the judge (pairwise A/B).
- Saving cases from **Logs & Traces**: traces do not store the question text.
