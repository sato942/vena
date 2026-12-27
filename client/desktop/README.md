# SimpleX and Vena

Windows x64 source preview for SimpleX Desktop 7.1.10. Use your existing local profile in two windows. Messages you send are real.

## Open both

1. Save drafts and finish calls. If SimpleX is running, choose **Quit** from its tray menu.
2. Open **SimpleX and Vena.exe**. Keep the `runtime` folder beside it.
3. Unlock SimpleX as usual. If you have several profiles, select the one you want. Press **F8** in SimpleX if Vena hasn't opened.
4. In Vena, look for **SimpleX Desktop** under your name. Choose a chat or press **Ctrl K** to find one. Press **Enter** to send.

**F8** in the SimpleX window opens or closes Vena. Closing Vena leaves SimpleX running. Hiding Desktop to the tray, locking the session in SimpleX or switching profiles can close Vena. Save unsent drafts first. To use SimpleX alone next time, quit from the tray and open your regular SimpleX shortcut.

The standalone **Vena.exe** uses its own profile. **Start shared test.exe** is for disposable test data. Neither opens your Desktop chats.

## Moving chats

Select **SimpleX migration guide** on Vena’s home screen or press **Ctrl M** there. The guide only shows instructions. You already share one Desktop profile on this PC. No upload is needed.

To switch away from Desktop, follow the [SimpleX migration steps](https://simplex.chat/docs/guide/managing-data.html#migrate-to-another-device). Starting migration stops chat on the source and can disconnect Vena. The separate [Vena Personal beta](../live/README.md#move-your-chats-to-vena) accepts compatible links on its welcome screen. This shared view cannot import links. Never run two copies of the same database.

## What works

- Read direct and group text, send and reply where permitted. **Ctrl F** searches loaded messages. Scroll up for older items in pages of 70, up to 700. SimpleX retains the full history available on this PC.
- Opening Vena loads the chat list. You choose which conversation to open. Vena leaves read status and receipts to Desktop.
- Use SimpleX for attachments, hidden or disappearing text, calls, invitations, edits, deletions, group administration and posting as a group. Use SimpleX alone for hidden profiles or a linked phone.
- If a send looks uncertain, check the conversation in SimpleX before sending again.

## How it works

The launcher starts the installed [Desktop application](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/apps/multiplatform/desktop/src/jvmMain/kotlin/chat/simplex/desktop/Main.kt) under Temurin with a local connector. It leaves the installed application files in place. Desktop runs one engine and receives all incoming events. Vena uses private pipes to request a filtered chat list, bounded history and text sends. The native view has no database connection, second event reader or listening port.

The connector runs inside Desktop and must be trusted with its session. It checks the local active profile, controller, app authorization and Desktop visibility. It closes the view when access ends. Keep the whole package in a trusted directory. This private, unsigned build uses version-specific internals. If a Desktop update changes them, use your ordinary SimpleX shortcut until a compatible build has been verified.

## Before first use

The launcher checks that Desktop has released its [single-instance lock](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/apps/multiplatform/common/src/desktopMain/kotlin/chat/simplex/common/SingleInstance.kt). Under that lock it takes one offline snapshot of files in `%APPDATA%\SimpleX` except the lock file. It protects the archive with [Windows Data Protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata), reads it back and compares each file to the source before opening Desktop. The first snapshot supports up to 48 MiB of source files.

Keep `%LOCALAPPDATA%\VenaDesktop\Before-Vena.zip.dpapi` private. It normally requires this Windows account and PC. It covers only that directory at first launch. It never refreshes or restores automatically. Restoring an old copy can lose newer messages and connection state. Never run a copy of an active profile. For ongoing backups or a move, use [SimpleX data management](https://simplex.chat/docs/guide/managing-data.html).

## Build from the client directory

Use Temurin JDK 25 and SimpleX Desktop 7.1.10 under Program Files, Blood 0.0.23, Clang 21, MSVC x64 build tools and Windows SDK. Place `yyjson.c`, `yyjson.h` and `LICENSE` from [yyjson 0.12.0](https://github.com/ibireme/yyjson/releases/tag/0.12.0) together. Choose a fresh output directory.

```powershell
.\desktop\build.ps1 -JsonDirectory .\deps\yyjson -OutputDirectory .\dist\Vena-Desktop
```

The build checks pinned JAR, DLL and yyjson hashes and packages the native view separately from the launcher. The build itself never starts Desktop. Keep test profiles disposable. The shared lab and personal builds are independent. Vena is AGPL-3.0-only. See LICENSE and yyjson-LICENSE.txt in the numbered runtime folder.
