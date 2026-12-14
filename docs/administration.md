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

**Settings > API Keys** creates keys for programs that call agents (see [API](api.md)). The key
(`sk-plat-...`) is shown **once**; only a hash is stored. Revoke a key at any time. A key acts in
its workspace with its creator's permissions, optionally narrowed to a set of scopes.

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

- **System status**: version, deployment mode, database (PostgreSQL, pgvector, schema version),
  cache, file storage (with a write test), email and SSO, number of accounts.
- **Single sign-on**: OpenID Connect issuer URL, client ID and secret, button label, allowed email
  domains; the redirect URI to register at your provider; a provider test.
- **Email server**: SMTP host, port, login, sender, STARTTLS; a test email to yourself.
- **Accounts**: all accounts with their sign-in method; **Copy reset link** creates a single-use
  password reset link valid 24 hours, to hand over when there is no email server;
  **Deactivate** cuts off someone who leaves (see below).
- **Directory provisioning (SCIM)**: the tenant URL and token your directory (Entra ID, Okta...)
  uses to create and deactivate accounts automatically (see below).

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
- API keys never give access to the instance settings. Directory provisioning (SCIM) only
  creates members.

On the SaaS, the instance settings belong to the platform operator. Each company's owner and
admins manage their own workspace in Members & Roles: a team offboards someone with **Remove**,
which hands their work in the team to its owner. Directory provisioning (SCIM) is not offered on
the SaaS, where one directory would reach other companies' accounts.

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

Only the platform operator can delete an operator account. Directory deletions (SCIM) still only
deactivate: deleting is a decision for an administrator.

Removing someone from your identity provider alone is not enough: the platform does not learn about
it until they try to sign in again. Deactivate the account here as part of your leaver process, or
let your directory do it for you (below).

### Directory provisioning (SCIM)

Connect your company directory so accounts follow people automatically: the directory creates an
account when someone is assigned to the platform, updates their name and email, and deactivates the
account the moment they are unassigned or disabled, with the same effect as **Deactivate** above.
It is available on self-hosted installs only; on the SaaS the section is hidden and the endpoint
answers 404.
The platform speaks SCIM 2.0 (RFC 7643/7644), which Microsoft Entra ID, Okta, OneLogin, JumpCloud
and Google Workspace (through a third-party connector) support.

1. In **Settings > Instance > Directory provisioning (SCIM)**, click **Create token**. Copy the
   tenant URL and the token: the token is shown only once.
2. In your directory, set up provisioning for the platform's application with that URL and token
   (see below), and assign the people or groups who should have an account.
3. Keep single sign-on on for the same directory: provisioned accounts have no password and sign in
   through it, with the same email.

Cloud directories call the tenant URL from the internet. If the platform is only reachable on your
internal network, let the directory's address ranges reach `/api/v1/scim/v2` through your firewall
or reverse proxy, or use Microsoft's on-premises provisioning agent.

**Microsoft Entra ID**: in your enterprise application, open **Provisioning**, set the mode to
**Automatic**, paste the URL as **Tenant URL** and the token as **Secret Token**, then **Test
Connection**. In the attribute mappings, map `userPrincipalName` (or `mail`) to `userName` and keep
`mail` mapped to `emails[type eq "work"].value`.

**Okta**: in the application, under **General > Provisioning**, choose **SCIM**. Use the URL as
**SCIM connector base URL**, `email` as the unique identifier field, check **Push New Users** and
**Push Profile Updates** (not **Push Groups**), and pick **HTTP Header** authentication with the
token. Then, under **To App**, enable **Create Users**, **Update User Attributes** and
**Deactivate Users**.

How the platform behaves:

| The directory | The platform |
| --- | --- |
| creates a person | creates the account as a member of the organization, or takes over an existing account with the same email |
| changes a name or email | updates the account |
| disables or unassigns a person (`active: false`) | deactivates the account: sessions, API keys and running agents cut, work handed over |
| deletes a person | deactivates the account and hides it from the directory; the account, its work and the audit log are kept |
| re-creates a deleted person | restores the same account |

Only users are provisioned: groups, roles and workspace membership are managed in the platform.
The directory only sees and manages the organization's members; other accounts are invisible to it. The
platform stores the name, email and directory identifier, and ignores the other attributes a
directory sends (job title, phone, department...). A directory cannot deactivate the last active
instance administrator. **Turn off** revokes the token; existing accounts are kept.
