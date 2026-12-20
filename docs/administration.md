# Administration

Workspace settings are under **Settings**. Instance settings (self-hosted) are under
**Settings > Instance**.

## Workspaces

A workspace holds its own agents, knowledge bases, MCP servers, provider keys, members, API keys,
traces and costs. Nothing is shared between workspaces.

- On a **self-hosted** instance, the organization created at setup is the main workspace; people
  who sign in with SSO for the first time join it as members.
- On the **hosted version**, each account starts with a personal workspace and can create team
  workspaces. Personal workspaces have no members, groups or invitations.

People who belong to several workspaces switch between them in **Settings**.

## Roles

| Role | Can |
|---|---|
| **Viewer** | Read agents, sessions, MCP servers, tools, memories and members. |
| **Member** | Viewer, plus chat with agents, upload attachments, run tools, write memories. |
| **Builder** | Member, plus create, edit and delete agents, manage MCP servers, read workspace traces and costs. |
| **Admin** | Builder, plus manage members, groups, workspace settings and API keys, and read the audit log. |
| **Owner** | Everything. |

Extra permissions can be granted to one member on top of their role. Role changes apply
immediately.

## Members and invitations

In **Settings > Members & Roles**, admins invite people by email with a role. The invitation is
sent by email when an email server is configured; otherwise the app shows the invitation link to
copy and send yourself. People who sign up through an invitation are verified by the invitation
itself and signed in at once.

Removing someone (the bin icon) is how a company administrator offboards a person who leaves:
their access to the workspace, its groups and their API keys for it end at once, their running
agents stop, and their agents, skills, knowledge bases and MCP servers go to the workspace owner
(or an active admin). Their account and their other workspaces, such as a personal one, are
untouched. The audit log records what was cut off.

## Groups

**Settings > Groups** creates groups of members. Agents shared with `groups` visibility are
available to the members of the selected groups only.

## API keys

API keys, for programs that call agents from outside the platform, are not offered in the
interface yet: they will come back with access levels and a per-agent limit. Keys created
earlier keep working until they are revoked or their owner is deactivated.

## Audit log

**Settings > Audit Logs** (owners and admins) lists who did what and when, newest first:

- sign-ins and profile changes, invitations, role changes, removals and groups;
- API keys, model providers and prices;
- agents created, edited, shared, published, restored and deleted; skills; knowledge bases and
  their documents; MCP servers; evaluations;
- tool calls approved or denied by a person, with the tool's name;
- instance settings, account deactivation, reactivation and deletion, directory provisioning;
- exports of the audit log itself.

Filter by kind of action, person (former members included) and period, and click an event to see
its details, IP address and identifiers. **CSV** and **JSON** download exactly what the filters
show, up to 50,000 events; each export is recorded. Events never contain secrets, instructions,
tool arguments or message content: only names and what changed.

The same data is available through the API: `GET /api/v1/workspaces/{id}/audit-logs` (filters
`action`, `actor_user_id`, `since`, `until`; pages with `cursor`), `/audit-logs/actors` and
`/audit-logs/export?format=csv|json`.

## Instance administration (self-hosted)

**Settings > Instance** is available to instance administrators: on a self-hosted install, the
owners and admins of the organization workspace; on the SaaS, only the platform operator. It lists every account of the instance. A team workspace's owner and admins
manage their own people in **Members & Roles**, which only shows their workspace.

- **System status**: version, deployment mode, database (PostgreSQL, pgvector, size, and whether
  the schema matches this version), cache, file storage (with a write test), free disk space for
  uploaded files (local storage), email and SSO, the last backup made with `backup.sh` (flagged
  when there is none or it is more than two days old), number of accounts. It only reads: the
  database connection itself is set in `.env` (see [self-hosted](self-hosted.md#use-your-own-postgresql)).
- **Single sign-on**: OpenID Connect issuer URL, client ID and secret, button label, allowed email
  domains; the redirect URI to register at your provider; a provider test.
- **Email server**: SMTP host, port, login, sender, STARTTLS; a test email to yourself. Use port
  587 with STARTTLS, or port 465, which is always encrypted. The server's certificate must be
  valid: for an internal relay signed by your own authority, add that authority to the backend
  container's trusted certificates.
- **Observability export** (self-hosted only): a copy of every trace to your own tool (Langfuse,
  Arize Phoenix, any OpenTelemetry receiver), with or without prompts and answers; a test trace.
  See [observability](observability.md#export-to-your-own-tools).
- **Accounts**: all accounts with their sign-in method; **Copy reset link** creates a single-use
  password reset link valid 24 hours, to hand over when there is no email server;
  **Deactivate** cuts off someone who leaves (see below).

Settings saved here take precedence over `.env`; the page shows "From .env" when they do not exist
yet. Every change is recorded in the audit log.

### Administrators

On a self-hosted install, the company's administrators are the **owners and admins of the
organization workspace** (the one created at setup). To name one, give them the **admin** role in
**Settings > Members & Roles**; to remove the rights, give them another role. Have two or three,
so the instance is never stuck when someone leaves or is away.

- The rights apply on the person's next request, without signing in again.
- Every change is recorded in the audit log and emailed to the workspace's other owners and
  admins, so an unexpected administrator is noticed quickly.
- Only an owner can change an owner's role, and a workspace always keeps one owner. When an
  administrator leaves, name their successor before deactivating them; the last active
  administrator cannot be deactivated.
- API keys never give access to the instance settings.

On the SaaS, the instance settings belong to the platform operator. Each company's owner and
admins manage their own workspace in Members & Roles: a team offboards someone with **Remove**,
which hands their work in the team to its owner.

### When someone leaves

**Settings > Instance > Accounts > Deactivate** cuts every way in at once:

- their open sessions end, in every browser, within seconds (no wait for a token to expire);
- their API keys are revoked, so scripts and integrations using them stop;
- their running agents are stopped;
- they can no longer sign in, with a password or through single sign-on, even if your identity
  provider still knows them.

Their agents, skills, knowledge bases and MCP servers are handed over, in each workspace, to the
workspace owner, or to the longest-standing active admin when the owner is the person leaving. In a
workspace nobody else administers, they stay with the account. Their conversations and the audit
log are kept. The audit log records who deactivated the account, what was cut off and who received
their work. You cannot deactivate your own account, nor the last active instance administrator.

**Reactivate** lets the person sign in again. Their former sessions and API keys stay revoked: they
sign in and create new keys. Work handed over stays with its new owner.

**Delete** appears once an account is deactivated, and removes it for good. It cannot be undone:

- deleted: the person's conversations and chat files, what agents remembered about them, and the
  workspaces only they used (such as their personal workspace), with everything in them;
- handed over: their remaining agents, skills, knowledge bases and MCP servers, as above, and
  each shared workspace they owned, which goes to its longest-standing active admin, who becomes
  owner. If a shared workspace has no other active owner or admin, deletion is refused until you
  make someone its admin;
- kept, without the account: usage and cost figures, agent runs, and the audit log, which records
  who deleted the account and its email address.

Only the platform operator can delete an operator account.

Removing someone from your identity provider alone is not enough: the platform does not learn about
it until they try to sign in again. Deactivate the account here as part of your leaver process.
