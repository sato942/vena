# Vena

**Vena brings personal messaging and group moderation together for [SimpleX Chat](https://simplex.chat/).** This repository is home to the Windows client, the Guard moderation service and the plans for optional server hosting.

| What you want to do | Start here | Status |
| --- | --- | --- |
| Chat with people and groups | [Vena Personal](https://github.com/sato942/vena/tree/main/client) | Windows preview. Build from source. |
| Moderate a group | [Vena Guard](docs/guide.md) | Working local inbox, with desktop, Docker and Python options. |
| Run chat and file servers | [Hosting](https://github.com/sato942/vena/blob/main/docs/proposals/README.md#hosting-in-settings) | Planned SMP and XFTP setup and management. |

The current source lets moderators [open a group’s Guard inbox](docs/guide.md#connect-vena-personal) from Vena Personal. The two identities stay separate. Guard can stay online independently. The [product plan](https://github.com/sato942/vena/blob/main/docs/proposals/README.md) also includes **Settings → Hosting**.

## Personal chat

Use the [shared launcher](https://github.com/sato942/vena/tree/main/client/desktop) to keep SimpleX Desktop and Vena open on one profile. To switch to Vena alone, review the [migration limits](https://github.com/sato942/vena/blob/main/client/live/README.md#move-your-chats-to-vena) first. Running both copies after a migration can [break message decryption](https://simplex.chat/docs/guide/managing-data.html#migrate-to-another-device).

## Group moderation

**Vena Guard** was previously called Rook. The [last Rook beta](https://github.com/sato942/rook/releases/tag/v0.2.0-beta.1) remains available for existing installations. New development and [issues](https://github.com/sato942/vena/issues) live here. Existing profiles, settings and launch commands remain compatible.

![Guard’s demo inbox with sample groups](docs/inbox.png)

**New in 0.2** · [Set penalties per rule](docs/guide.md#escalation), [delay posting for new members](docs/guide.md#new-members) and [respond to sudden waves of joins](docs/guide.md#raid-protection).

## Get started with Guard

Run Guard on **one computer**. Open the inbox there or [pair a phone](docs/install.md#use-another-device). Keep that computer on. The commands below start the moderation bot.

- **Desktop** — [Choose a Windows, macOS or Linux build](docs/install.md#desktop). Extract the full archive and open **Rook** for the published beta.
- **Always on** — [Use Docker](docs/install.md#docker) on a server you control.
- **Python** — [Install the wheel](docs/install.md#python) or use the Windows source steps below.

**Already using Vena?** Stop the old copy and [keep your profile](docs/install.md#keep-your-profile) before changing how you run it.

## Try the demo from Windows source

Extract the source into its own folder. Open PowerShell there and run these commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start an isolated demo with fictional groups. This mode cannot connect to SimpleX.

```powershell
.\.venv\Scripts\python.exe app.py --demo-only --port 18476 --open
```

Choose **Why flagged** under a message, then **Keep**. Open **Activity** to see your decision. Choose **Settings → Quit Vena** when you finish.

## Connect a group

1. Open **Vena**. For the Windows source setup, run `.\.venv\Scripts\python.exe -m simplex_chat install` once, then double-click **Start Vena.cmd**.
2. Choose **Connect SimpleX → Start in preview**. Skip this if Docker already connected.
3. Create a one-time link and open it privately in your own SimpleX app. Vena uses a separate profile on this computer.
4. Invite the bot shown in Settings to a private test group as **Moderator**. Accept the invitation in Vena’s settings.
5. Open **Rules → Test rules** to see what would happen to a sample message.

| Mode | What happens |
| --- | --- |
| Demo | Sample data only. Reset it in Settings. |
| Preview | Vena receives messages and flags matches. It cannot moderate the group. |
| Live | Vena can remove posts and act on members in the group you enable. Review its rules first. |

**Preview controls moderation.** Group setup actions are real. Automatic replies, private alerts and daily summaries have separate switches and can send messages in Preview. Leave all three off for a silent trial. Restarting Vena turns them and Live off.

## Privacy

Protect the [profile folder](docs/install.md#keep-your-profile). It holds identity keys, chat databases, reviews and notes. Back it up with Vena stopped. Keep the local port private. Remote access is off by default.

Closing the browser leaves Vena running. Use **Settings → Quit Vena** on the host or `docker compose stop`.

[Read the guide](docs/guide.md) for roles, filters, bans, replies and data retention. [Development notes](docs/development.md) cover testing and packaging.

Vena is an independent project. Guard uses the [SimpleX Chat Python SDK](https://pypi.org/project/simplex-chat/7.1.3/). The client uses Blood and the SimpleX native core.

## License and contributions

Copyright © 2026 Rook and Vena contributors. Vena is free software under the [GNU Affero General Public License, version 3 only](LICENSE) (`AGPL-3.0-only`). It comes without warranty. Third-party dependencies retain their own licenses.

Find this build’s source in **Settings → Source code**, in the bot’s SimpleX profile and in enabled `/help` replies. If you run a modified version, [update the source links](docs/development.md#source-links) to match it.

[Contributions are welcome](CONTRIBUTING.md). Please use sample data when reporting problems.
