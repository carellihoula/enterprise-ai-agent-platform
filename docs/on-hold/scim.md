# Directory provisioning (SCIM), on hold

This feature is not part of the current release: the code is in place but switched off, and it is
not shown in the app or in the published documentation. It comes back once it has been tested with
real directories (Microsoft Entra ID, Okta).

To try it on a test install: set `SCIM_ENABLED=true` in the backend environment and
`FEATURES.scim = true` in `frontend/src/lib/features.ts`.

The guide below is the one to publish in `administration.md` when the feature returns.

## Directory provisioning (SCIM)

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
