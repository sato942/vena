# Windows migration verification

Vena Personal 0.2.2 · 27 December 2026 · Local evaluation

## Scope

This receiver follows the [SimpleX migration flow](https://simplex.chat/docs/guide/managing-data.html#migrate-to-another-device). The source stops chat, exports its encrypted databases and uploads a ZIP via XFTP. Only one client can use the transferred identity. Use the separate shared launcher for simultaneous access.

The native worker uses the [SimpleX standalone download commands](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/src/Simplex/Chat/Library/Commands.hs) with a throwaway controller. It checks the [migration network metadata](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/apps/multiplatform/common/src/commonMain/kotlin/chat/simplex/common/views/migration/MigrateFromDevice.kt) before connecting. Vena supports direct downloads with compatible network settings. It has no Tor or proxy setup here.

The [archive layout](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/src/Simplex/Chat/Archive.hs) allows the chat and agent databases, attachments and wallpapers. The receiver streams selected entries into a new directory, checks sizes and CRC, and refuses collisions. The link and passphrase go from a masked Windows editor to the startup worker. There is no command-line or configuration option for either secret.

Vena asks the engine to unlock the staged pair without schema changes. It requires one visible user and a readable chat list. No network subscriptions for this identity begin until the user clicks **Start in Vena**. A same-volume directory rename without replacement installs the pair and files. Vena checks the passphrase again on future launches. Use a fresh transfer from a stopped source. Vena cannot verify the other device remains stopped or detect a stale link.

## Observed with disposable data

- SimpleX Desktop 7.1.10’s Windows DLL created the original account and an independent peer. The sender used the official core export and upload commands. The fixture added direct-network metadata in the Desktop link format. It did not automate the official Desktop GUI.
- A separate transport check downloaded the identical ZIP through real XFTP servers. The receiver test used Vena’s pinned standalone Windows core 7.1.7.0. The test executable used the same startup worker and Blood controls with isolated storage, programmatic inputs and offscreen rendering.
- An invitation link and a wrong database passphrase were rejected. Enter did not confirm the move. Cancelling before activation left no installed destination or temporary directory.
- The next transfer opened direct and group history, preserved a sample file, received a direct message queued while the source was stopped, and sent a reply received by the peer. Reopening with the same passphrase showed the transferred history. Source database hashes matched before and after the receiver runs.
- After the first restart the test added a second personal profile in Vena. A second restart required the database passphrase and opened the new profile. Switching to the transferred profile showed the original direct and group history. This only applies to adding profiles after activation. An incoming archive must still contain one visible personal profile.
- An early test closed the receiver immediately after queueing its reply. Delivery was unconfirmed in that run. The repeated tests waited for sender status and checked actual receipt at the peer.
- A separate local extraction check accepted a synthetic valid layout and rejected nine malformed inputs including missing data, traversal, a reserved Windows name, a file stream, duplicate names and corrupt contents.

No personal link, passphrase, live chat contents or bot data were used in these tests. The user’s actual transfer has not been verified. Mobile senders, very large histories and unusual network settings remain untested. Incoming media is outside the chat UI. There is no built-in reverse migration.

## Repeat the isolated test

From `client/` in a source checkout, use `python -B .\live\lab\move.py .\deps\core .\deps\yyjson .\deps\miniz`. The command below uses the directory layout of the packaged build.

Use the build dependencies in [README](README.md), Python 3.12 and installed Windows SimpleX Desktop 7.1.10. The script requires network access. It exchanges synthetic messages and uploads a synthetic archive to SimpleX relays. The fixture generates all identities and credentials locally. It takes only dependency directories as arguments and never needs Desktop to quit.

```powershell
python -B .\source\live\lab\move.py .\core .\source\yyjson .\source\miniz
```

The test driver is compiled into a temporary directory with `VENA_LAB`. Its database directory is fixed beside the disposable executable. Production builds exclude this driver.
