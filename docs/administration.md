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

## Groups

**Settings > Groups** creates groups of members. Agents shared with `groups` visibility are
available to the members of the selected groups only.

## API keys

**Settings > API Keys** creates keys for programs that call agents (see [API](api.md)). The key
(`sk-plat-...`) is shown **once**; only a hash is stored. Revoke a key at any time. A key acts in
its workspace with its creator's permissions, optionally narrowed to a set of scopes.

## Audit log

**Settings > Audit Logs** lists security-relevant actions with their author, date and IP address:
sign-ins, invitations and role changes, API keys, instance settings changes and password reset
links.

## Instance administration (self-hosted)

**Settings > Instance** is available to instance administrators (the account created at setup):

- **System status**: version, deployment mode, database (PostgreSQL, pgvector, schema version),
  cache, file storage (with a write test), email and SSO, number of accounts.
- **Single sign-on**: OpenID Connect issuer URL, client ID and secret, button label, allowed email
  domains; the redirect URI to register at your provider; a provider test.
- **Email server**: SMTP host, port, login, sender, STARTTLS; a test email to yourself.
- **Accounts**: all accounts with their sign-in method; **Copy reset link** creates a single-use
  password reset link valid 24 hours, to hand over when there is no email server.

Settings saved here take precedence over `.env`; the page shows "From .env" when they do not exist
yet. Every change is recorded in the audit log.
