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
call or user, with a timeline. Costs use the **public list price** of each model (from the
bundled model catalog) until you set **your own price**, for negotiated rates or models the
catalog does not know; your prices always win. Each call keeps the price it was computed with
(`catalog:...` or your price's version), so editing a price never rewrites past costs, and
calls that had no price at all are priced when you add one. `MODEL_CATALOG_PRICES=false` turns
catalog prices off.

## Export to your own tools

Traces are also OpenTelemetry spans. Set `OTEL_EXPORTER_OTLP_ENDPOINT` (OTLP/HTTP) to send them to
your collector (Grafana Tempo, Jaeger, Datadog, Honeycomb...), with `OTEL_EXPORTER_OTLP_HEADERS`
for authentication. Nothing leaves the instance unless an exporter is configured.

`TELEMETRY_ENABLED=false` turns tracing off entirely, including the in-app views.

## Health

- `docker compose ps` shows the backend as `healthy` once it answers its health check.
- **Settings > Instance > System status** checks the database, pgvector, the cache, file storage,
  email and SSO from the app.
