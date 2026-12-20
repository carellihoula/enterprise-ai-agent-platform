# Enterprise adoption roadmap

What a company needs before it adopts the platform, checked against the code on 2026-12-15.
Items are ordered by impact: each phase removes the blocker that would stop a company at that
stage (trying it, getting it approved, getting value, buying it).

Status legend: **Done** (in the code), **Partial**, **Missing**.

## Where the platform stands

| Area | Status | What exists |
|---|---|---|
| Self-hosted install | Done | One command (`curl .../get.sh \| bash`) with questions for address, HTTPS and database, startup checks and `doctor`, Caddy with automatic HTTPS, backup and restore scripts, own PostgreSQL supported |
| Published images | Done | `release.yml` publishes multi-arch images (amd64, arm64) on GHCR for each `v*` tag, and a GitHub release with the self-hosted bundle and `get.sh` |
| Public repository | Partial | The GitHub repository is public; no `SECURITY.md`, `CONTRIBUTING.md` or `CHANGELOG.md` yet |
| SSO | Partial | OIDC (Entra ID, Google, Okta, Keycloak) with domain restriction, tested from the admin page; no SAML, no SCIM |
| Roles and sharing | Done | Five roles, groups, agent sharing with users and groups |
| Audit log | Mostly done | About 60 actions (auth, members, groups, keys, agents and versions, skills, knowledge, MCP, evals, tool approvals, instance, exports), filters, pages, CSV/JSON export. Missing: retention setting, SIEM streaming |
| Local models | Done | Ollama, vLLM, LM Studio, any OpenAI-compatible endpoint; local embeddings |
| Cost tracking | Done | Every model call traced with tokens, latency and cost, per agent and workspace |
| Observability export | Done | Self-hosted: every trace sent to Langfuse, Arize Phoenix or any OpenTelemetry tool, content optional and masked |
| Spending limits | **Missing** | Costs are visible but nothing stops a workspace or agent at a budget |
| Evaluations, versions, approvals | Done | Datasets and LLM judge, published versions, human approval of sensitive tools |
| Knowledge sources | Partial | File uploads (PDF, Office, spreadsheets as SQL tables); no connector that syncs a company source |
| MCP | Partial | Remote servers; a catalog of 5 sandboxed stdio servers (fetch, time, sequential-thinking, playwright, everything) |
| Agent templates | **Missing** | Every agent starts blank |
| Chat channels | **Missing** | Agents are reachable in the web app and through the API only |
| Kubernetes, replicas | Missing | Listed as planned in `docs/README.md` |
| Security hygiene | Partial | Critical and high Dependabot alerts fixed (5 open: 4 medium, 1 low); no `SECURITY.md` |

## Phase 1: anyone can try it (blockers)

Without these, a company cannot install the platform at all, whatever its features.

1. ~~**Fix the critical and high Dependabot alerts.**~~ Done; the remaining medium and low alerts
   are next. A security team looks at this first.
2. **Publish the first release.** `PLATFORM_VERSION` is pinned to `0.1.0` and the images carry the
   tag's version. Left to do: tag `v0.1.0`, let `release.yml` push the images, and make the GHCR
   packages public.
3. **Test the install from scratch** on a clean VM with the published images, following
   `docs/self-hosted.md` word for word.
4. **Add the community files** to the now public repository: `SECURITY.md` (how to report a vulnerability, supported
   versions), `CONTRIBUTING.md` and a `CHANGELOG.md`.
5. **Show it in the README**: a 30-second GIF (create an agent, attach a knowledge base, chat, open
   the trace and the cost), and the install in three commands at the top.

## Phase 2: IT and security can approve it

6. **Finish the audit log.** Actions, filters and the CSV/JSON export are done; a retention
   setting is missing.
7. **Stream audit events to a SIEM**: a webhook or syslog target (Splunk, Elastic, Sentinel).
8. **Spending limits** per workspace and per agent (monthly budget, alert at 80%, block at 100%).
   Cost tracking already gives the figures.
9. **Data retention** for conversations, traces and uploaded files, set per workspace.
10. **Security page** in the docs: where data goes with each provider, what is encrypted, what is
    logged, and how the audit log and human approvals help with GDPR and the EU AI Act.
11. **SAML and SCIM** for companies whose identity provider only offers SAML, and so leavers lose
    access automatically. SCIM is built but on hold until it is tested with Entra ID and Okta
    (see `docs/on-hold/scim.md` in the repository). Good candidates for the paid edition (see phase 4).

## Phase 3: value on the first day

12. **Agent templates** by business use: internal knowledge assistant, HR policy questions,
    customer support with escalation, contract review, finance reporting over spreadsheets.
    Each one comes with instructions, suggested tools and an evaluation dataset, so the company
    sees a working agent within an hour.
13. **Knowledge connectors** that keep a source in sync: SharePoint and OneDrive first (most
    European companies), then Confluence, Google Drive and Notion.
14. **Microsoft Teams and Slack channels**: talk to a published agent where people already work,
    with the same permissions and approvals.
15. **A larger MCP catalog** of business systems (Jira, GitHub, PostgreSQL, ServiceNow).

## Phase 4: companies can buy it

16. **Commercial license next to AGPL-3.0.** Many legal teams refuse AGPL; a commercial license
    removes the obligation to publish changes.
17. **Enterprise edition**: SAML, SCIM, SIEM streaming, advanced retention, high availability, and
    support with response times. The open edition stays complete for a single team.
18. **Kubernetes (Helm chart) and several backend replicas**, for companies that run everything
    on Kubernetes.
19. **Signed images and an SBOM** in `release.yml` (cosign, Syft), plus an image scan (Trivy).

## Getting known

- A public demo instance, without sign-up, reset every night.
- Honest comparisons with Dify, Flowise and Langflow: self-hosting, governance, evaluations, cost
  tracking and context visibility are the differences to put forward.
- Technical articles from features that are rare elsewhere: measuring the real context sent to a
  model, evaluating an agent before publishing it, keeping tool output out of the context.
- European positioning: data sovereignty, GDPR, EU AI Act, local models.

## If only three things get done

1. Phase 1 entirely: published images, a tested install, `SECURITY.md`.
2. A complete audit log with spending limits.
3. Five agent templates with their evaluation datasets.
