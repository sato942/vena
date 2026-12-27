# Vena · One app for SimpleX communities

**Product plan.** [Personal chat](../../client/README.md) works as a Windows preview. [Vena Guard](../guide.md), formerly Rook, works independently and offers a [room inbox in Personal](../guide.md#connect-vena-personal). [Hosting](../../hosting/README.md) opens in Settings for a prepared Linux server. The remaining controls and [illustrated layout](client-layout.html) are design work.

[Project home](../../README.md) · [Client and performance](desktop-client.md) · [Blood evaluation](blood.md) · [Suggested order](#suggested-order)

## Identity and scope

Use **Vena** for the app, **Vena Guard** for the moderation bot and **Hosting** for server management in Settings. Vena evokes the vessels that carry information through a network. The [split V](../../web/rook.svg) uses vermilion `#E74735`. Keep the mark recognizable at icon size. Pair it with the warm light and charcoal dark themes in [the current stylesheet](../../web/rook.css). Avoid blue, decorative gradients, medical crosses and literal blood imagery.

This repository is the home of Vena. Existing Rook profiles and historical downloads remain available. Trademark and domain availability have not been established.

## One app, optional services

Give people a single download and one place to work. Someone joining a book club should be able to start chatting without setting up a bot, renting a server or seeing an admin dashboard.

| Who | What they open | What runs |
| --- | --- | --- |
| Member | **Vena** opens to chats | Personal SimpleX profile and chat interface |
| Moderator | **Room → Moderation** opens Guard's inbox for this room. Admins and owners can also pair for rules and member actions | A separately authorized local or remote bot |
| Operator | **Settings → Hosting** shows installed services | Only the services selected on the host |
| Existing bot operator | The current moderation inbox | Guard can still run on its own, including in Docker |

**Example** — Alex opens General and sees a conversation. In Print Club, where Alex has connected a bot and has access, the room menu also offers **Moderation**. Opening it shows that room's reports. Back returns to the same conversation, scroll position and draft. Hosting never takes up space in the chat sidebar.

### What belongs together

Share the navigation, theme, accessibility settings, connection status and updates. Keep one inbox for moderation cases. Default to the current group, allow **All groups** in Inbox and Activity, and keep rules and member actions tied to a named group. Keep the official SimpleX apps usable with or without Vena.

### What needs to stay independent

- **Personal chat** opens quickly from its own local profile. Load moderation and hosting controls on demand. A chat-only install should have no bot runtime, relay binaries or background admin polling.
- **Guard** uses a separate identity, database and permissions. Connect to an existing instance or install it on demand. A group role alone never authorizes access to the bot's other groups. Check scope on the service. Existing full-admin pairing is too broad for delegating individual rooms.
- **Hosting** manages optional messaging (SMP), file transfer (XFTP) and bot services. Pair the host separately. Keep server credentials out of chats and group invitations. A hosting login should grant no automatic access to private messages.
- **Lifecycle** — Closing the window can leave Guard and the relays running on their host. If that host sleeps or shuts down, those services stop. A remote host can stay on while the laptop is off. Show **Close window**, **Stop Guard** and **Stop server** as distinct actions where relevant. Keep Preview on Guard restart.
- **Failure handling** — A stopped bot should show **Moderation unavailable** in its room while chat stays usable. A lost management connection does not prove a relay stopped. Show the last known state and check it again before retrying a change.

Bundling every service into the chat process would couple crashes, updates and resource use. Three separate desktop applications would duplicate navigation and setup. A shared interface with optional services lets us keep the client light and retain headless operation.

**Client priority** — See the [performance targets](desktop-client.md#performance-first). Compare startup, typing, room switching, memory and idle CPU with chat alone, a busy local Guard and a remote Guard. Count all local helpers. A disconnected admin service must never delay typing.

## A simpler invitation

SimpleX already provides [links and QR codes](https://simplex.chat/docs/guide/making-connections.html) and [installation help on invitation pages](https://simplex.chat/contact/). Vena already manages group links, including short links and QR codes. The missing piece is context for someone who has never used SimpleX or met the group.

**Proposed flow** — In **Group → Group link**, choose **Create welcome page**. Preview the page on a phone and desktop before exporting it.

> **Field Notes**
>
> Weekend photo walks. All cameras welcome.
>
> Please ask before sharing a portrait. New members need approval.
>
> **Join in SimpleX** · **Get SimpleX**
>
> Already on your phone? Open the link or copy it into SimpleX.
> On a computer? Scan the group QR code with your phone.

- Start with the group image, name, short description, rules and any approval or posting wait. Let the admin choose what to publish. Keep private details out of previews.
- Offer the right app download for the device, with a manual choice. After installation, return to the same invitation. Explain how to choose an incognito profile when available and what name other members will see.
- Show **Copy link** when opening the app fails. Explain that the link creator may need to come online and a moderator may need to approve the request. A static page cannot verify a join.
- Export a standalone page with local assets, no trackers and no dependency on Vena's admin interface. Hosting is optional. Anyone with the page can obtain its group link. For restricted groups, prefer a private invitation and enable approval as needed.
- Revoking a group link and taking down a page are separate actions. Show an outdated-link warning in Vena when a known export needs replacing. Copies already distributed cannot be recalled.

**First test** — A first-time user can install and join from a phone, and an existing user can scan from a second screen. Test a pending request and a revoked link too. Neither path should require a server address, Vena account or admin access. See [how SimpleX handles group invitations](https://simplex.chat/docs/guide/secret-groups.html).

## Hosting in Settings

The [Linux operator preview](../../hosting/README.md) supports installation and independent service controls on an existing Docker Compose host. Initial SSH setup still requires an administrator. A VPS is a rented computer running those services. It is optional for people using Vena.

| Setup choice | What runs | How we would check it |
| --- | --- | --- |
| Messaging | [SMP relay](https://simplex.chat/docs/server.html) | Create a test connection and deliver a sample message between test profiles |
| Files | [XFTP server](https://simplex.chat/docs/xftp-server.html) | Upload and retrieve a small disposable file, then compare its contents |
| Moderation | [Vena Guard](../install.md#docker) with a persistent bot profile | Check the inbox and confirm Preview on restart |
| All three | Separately managed services on one host | Run each check and test restarting one service independently |

### Installation

1. **Choose a host.** Start with an existing Linux server. Check the operating system, architecture, disk space, Docker availability and existing services. Show conflicts before changing anything.
2. **Choose services.** Explain what each does and which require public access. Suggest hostnames for the selected services and check DNS, reachability, port conflicts and certificate requirements. Skip relay setup for a bot-only install.
3. **Review and install.** Show the planned changes, storage locations, network exposure and recovery steps. Handle service configuration, certificates and persistent data. Leave working services alone if a new service fails.
4. **Connect a device.** Offer the relevant private server address and a QR code where the app supports it. Guide the user through SimpleX settings. Verify an actual connection separately from copying the address.

Start with private access. A [messaging server QR code can include its access password](https://simplex.chat/docs/server.html). Never put one on a welcome page. Clearly distinguish **Join group**, **Add server** and **Pair Vena admin device**. The last one grants access to moderation controls.

### Everyday view

Show only installed services. The following is an example, with fictional values.

```text
Home server                              Checked just now

Messaging                               Test message received
Files                                   Test transfer passed
Vena Guard                              Connected · Preview

Storage                                 4.2 of 50 GB

Connect a device                        Settings
```

If only the process is running, say **Running · delivery untested**. Show the time of the last check. When something fails, show one next action, such as **Check domain**. Offer the technical details on demand.

Under **Settings**, provide updates with rollback guidance, storage limits, access management, certificate renewal, optional outage alerts, backup and restore, and diagnostics that redact private data. Keep the administrative interface private. Keep relay identities, file data and bot profiles separate. A backup check should include an isolated restore with no second live copy of the bot.

### Later hosting options

- **Guided migration** — Stop the old host, verify the backup, restore the same identities, check access and resume deliberately. Keep a recovery path to the stopped host.
- **Home server or Raspberry Pi** — Verify ARM hardware, dependencies, disk durability, public reachability and recovery from power loss before claiming support. A private bot-only installation is a useful first target.
- **VPS setup** — Start with a server the user already owns. Later offer provider-specific deployment with costs and permissions visible before provisioning.
- **Private sharing** — Give invited people the minimum details needed to use the selected service. Explain who can reuse a shared credential and what changing it will affect.

## Network settings in Vena Guard

Guard now has a read-only [Network view](../guide.md#guard-network) in **SimpleX settings**. The profile’s saved hosts load on demand. Personal has its own network settings. Connection diagnostics and server changes are still proposed.

| Proposed control | Evidence or work still needed |
| --- | --- |
| View servers | Verified `APIGetUserServers` on a temporary 7.1.3 profile. The browser receives only first hostnames and configuration flags. Operator and server settings both affect the enabled count. |
| Check connection | Distinguish saved settings, network reachability and confirmed message or file delivery. Require consent before sending test traffic. |
| Add, change or restore servers | The SDK declares `APIGetNetworkConfig` and `APISetNetworkConfig`. These do not establish that it can replace a server list. Verify the native command, read back changes and test rollback on a disposable profile first. |
| Import, export or share | Preview changes, warn about embedded passwords and support private transfer. Verify actual import formats with each supported client. |

Until writes are proven, offer instructions for [configuring the official app](https://simplex.chat/docs/guide/app-settings.html). Keep default operators available. Explain the privacy trade-off of relying on a single operator.

**What owning a server changes** — A relay transports messages. It does not own a community or set every member's server choices. Changing Guard's server list affects only the bot. [Existing connections do not automatically move](https://simplex.chat/docs/server.html). An admin cannot move a whole group by changing one setting.

## Community starter kit

Offer **Create a community** as an optional guided flow. Start with a single ordinary SimpleX group.

1. Choose a name, picture and who can join.
2. Review privacy, visible history, member permissions and any approval or posting wait.
3. Pick moderation rules, test them with examples and show the required bot role.
4. Set a welcome message and preview the invitation page.
5. Review the real group changes, then create the group or connect an existing one. Offer hosting setup separately.

Creating a group or link has real effects even in Preview. Keep moderation, automatic replies and private alerts as independent choices. If setup stops midway, show what exists and let the admin resume without duplicating groups or links.

## Suggested order

1. **Prove the chat client.** Test a personal profile against the official app and measure responsiveness with large histories. Keep the existing bot working independently.
2. **Connect Guard.** Read-only inbox access and optional review decisions now use one group grant. Continue with room-specific rules and member management. Preserve access checks for every operation and reuse Guard's moderation logic.
3. **Extend Hosting in Settings.** The [preview](../../hosting/README.md) supports setup, service controls, encrypted backups, offline recovery and manually staged updates with limited rollback. Public reachability checks, production restore, access management and outage alerts remain open.
4. **Simplify onboarding.** Offer the standalone welcome page and guided community setup. Neither requires self-hosting.

The welcome page can also be tested independently with users of the official apps. Keep the [desktop client experiment](desktop-client.md) usable without an admin service.
