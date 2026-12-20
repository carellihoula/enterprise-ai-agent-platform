# Observability

Every run is traced: you can see what an agent did, how long it took and what it cost. Reading
workspace traces and costs needs the **builder** role or above.

## Logs & Traces

Each run is a trace with its steps:

- every **model call**: provider, model, prompt and completion tokens, latency, status;
- every **tool call**: arguments, result, duration, success or error;
- delegations to sub-agents, nested under the run.

Filter by time range and status to find failed or slow runs, then open one to see why it answered
the way it did.

## Usage

**Usage** sums tokens and costs over a time range, broken down by agent, model, tool, kind of
call or user, with a timeline. Costs come from a **price list** per model that you can edit, for negotiated
prices or models the list does not know yet; changing a price updates the cost figures.

## Export to your own tools

On a self-hosted install you can send a copy of every trace to the observability tool your
company already runs: Langfuse, Arize Phoenix, Grafana Tempo, Jaeger, Datadog, Honeycomb, or any
OpenTelemetry receiver. Logs & Traces and Usage keep working; the export is a copy.

The hosted version (SaaS) has no export: several companies share it, so traces stay in the
platform's own views, where each company only sees its own workspace.

### Set it up

An instance administrator opens **Settings > Instance > Observability export**:

1. Switch on **Export traces** and pick the **Tool**: Langfuse, Arize Phoenix, or **Other
   (OpenTelemetry)** for anything else. The tool only changes the suggested address and the
   credential fields; every tool receives the same OpenTelemetry traces.
2. Enter the **Address** of the tool, as the backend server reaches it, and its credentials (see
   the sections below).
3. Choose whether to **Include prompts and answers** (see below).
4. **Save**, then **Send test trace**: the result says whether the tool accepted it, or why not
   (address unreachable, credentials refused).

Changes apply without a restart, within 30 seconds on every backend process. Keys are stored
encrypted and never shown again; the change is recorded in the audit log.

Before anything is saved in the app, the section shows **From .env** and uses these variables of
`deploy/self-hosted/.env`, convenient to configure the export at installation:

| Variable | Description |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Address of the OTLP/HTTP receiver. `/v1/traces` is added for you. |
| `OTEL_EXPORTER_OTLP_HEADERS` | Authentication headers, as `key=value,key2=value2`. |
| `OTEL_EXPORT_CONTENT` | `true` to include prompts and answers. Off by default. |
| `OTEL_SERVICE_NAME` | Service name shown in your tool. Defaults to `enterprise-ai-agent-platform`. |

Once the section is saved in the app, these variables are ignored.
`TELEMETRY_ENABLED=false` turns tracing off entirely, including the in-app views.

### What is sent

One trace per agent answer, workflow run and evaluation attempt, described twice so that tools
read it without configuration: with the
[OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/) (`gen_ai.*`,
read by Langfuse, Datadog and others) and with OpenInference (`openinference.*`, `llm.*`, read by
Arize Phoenix):

| Span | Contains |
|---|---|
| `invoke_agent <agent>` | The run: agent name and version, conversation (`session.id`), user (`user.id`), tags. Approvals asked and given, and actions blocked by a policy, appear as events with the tool and the reason. |
| `chat <model>` | Each model call: provider, model, request settings (temperature, max tokens), why the model stopped, input, output and cached tokens, time to first token, cost at your prices. |
| `execute_tool <tool>` | Each tool call: name, duration, success or error. |
| `Workflow <name>` | A workflow run, with one `invoke_agent` span per step. |
| `Evaluation <dataset>` | One attempt on one case: the agent, then the `judge`, then the verdict (`platform.eval.status`, `platform.eval.score`, one line per criterion). All attempts of a run share a session. |

Every span reports success or failure; a failure carries its error message (provider errors such as
`503 UNAVAILABLE` included), with personal data masked. Model calls made outside a conversation
(memory upkeep, connection tests) are traces named after their purpose.

Users are identified by their platform ID, not their email. A sub-agent has its own `invoke_agent`
span inside the run that delegated to it.

### Prompts and answers

By default no conversation content is sent: your tool shows what ran, how long it took and what it
cost, but not what was said. Switch on **Include prompts and answers** to also send:

- the question and the final answer, on the run span;
- the messages sent to the model and its answer, on each model call (`gen_ai.input.messages`,
  `gen_ai.output.messages`);
- the arguments and the result of each tool call.

Before it leaves the instance, content goes through the same masking as the
[DLP policy](security.md#governance-policies): API keys, bearer tokens and email addresses are
replaced by markers, for every agent. Long texts are cut at 16,000 characters, and images and files
are replaced by a marker. Content is only exported: the in-app trace view never stores it.

Your observability tool then holds conversation content. Treat it like the platform's database:
access control, retention, and a data processing agreement if it is a cloud service.

### Langfuse

Works with Langfuse Cloud and self-hosted Langfuse (v3 or later).

1. In Langfuse, open **Project settings > API keys** and create a key pair.
2. In **Observability export**, pick **Langfuse** and enter the address:
   `https://cloud.langfuse.com/api/public/otel` (EU) or
   `https://us.cloud.langfuse.com/api/public/otel` (US) for Langfuse Cloud, or your own Langfuse
   address followed by `/api/public/otel`.
3. Paste the **Public key** (`pk-lf-...`) and the **Secret key** (`sk-lf-...`), save, and send a
   test trace. It appears in Langfuse's **Tracing** within a few seconds.

In Langfuse each answer is a trace named after the agent, with the model calls as generations and
the tool calls as tools. **Sessions** groups the traces of a conversation, **Users** groups them by
person, and the agent name and the kind of call (`chat`, `eval`...) are tags you can filter on.
Langfuse computes its own costs from its price list; the platform's cost, at your negotiated
prices, is in the `platform.cost_usd` attribute of each generation.

If the platform and Langfuse run with Docker on the same server, use Langfuse's address as seen
from the backend container (for example `http://langfuse-web:3000/api/public/otel` on a shared
Docker network), not `localhost`.

### Arize Phoenix

Pick **Arize Phoenix** and enter Phoenix's address, for example `http://phoenix:6006`. If
authentication is on in your Phoenix, create a system API key in **Settings > API Keys** and paste
it in **API key**. Each answer appears in your project as an agent span with its model calls (LLM)
and tool calls (TOOL), tokens and, when included, inputs and outputs.

### Other tools

Pick **Other (OpenTelemetry)** for Grafana Tempo, Jaeger, Datadog, Honeycomb or an OpenTelemetry
Collector. Enter its OTLP/HTTP receiver (usually port 4318), for example
`http://otel-collector:4318`, and the authentication header your vendor documents in **Headers**,
as `key=value` pairs separated by commas. A collector can also forward the traces to several
tools at once.

### Troubleshooting

- **Send test trace fails with "Could not reach"**: the backend server cannot reach the address.
  `localhost` is the backend container itself; use the tool's name on the Docker network or the
  server's address.
- **Credentials refused (401 or 403)**: for Langfuse, check that both keys belong to the project
  you are looking at; for other tools, the header name and value.
- **The test works but no conversation shows up**: the export applies within 30 seconds on every
  backend process; the backend logs `[Telemetry] Trace export to ...` when it switches.
- **Traces without inputs and outputs**: **Include prompts and answers** is off.

## Health

- `docker compose ps` shows the backend as `healthy` once it answers its health check.
- **Settings > Instance > System status** checks the database, pgvector, the cache, file storage,
  disk space, email, SSO and the last backup from the app.
