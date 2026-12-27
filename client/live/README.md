# Vena Personal 0.3.0 Beta 1 · Windows x64

This experimental Blood client sends and receives **real SimpleX messages**. Extract the [Windows ZIP](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/Vena-Personal-0.3.0-beta.1-windows-x64.zip) and open `Vena.exe`. The build is unsigned and requires the Visual C++ x64 runtime. Try a new profile first. Guard runs independently.

**Upgrading?** Quit the older Vena Personal window and open the new build from its own folder. Keep the new `core` folder beside the executable. Existing Vena profiles reopen normally.

## Move your chats to Vena

**Choose one setup.** To use both windows together, keep the separate **SimpleX and Vena** launcher. Migration makes Vena Personal the only active client for the transferred profile. [SimpleX warns that running both copies can break message decryption](https://simplex.chat/docs/guide/managing-data.html#migrate-to-another-device).

Migration is experimental. Use it only for a single visible personal profile, with a compatible database version and direct network access. Existing Vena profiles cannot be replaced or merged. The archive limit is 512 MiB compressed and 1 GiB expanded. Access to older attachments after migration is unverified. Calls and moving back to SimpleX from Vena are still missing. Keep a current protected export before moving. A stale backup can disrupt active conversations.

1. On **Welcome to Vena**, choose **Migrate from SimpleX** or press **Ctrl M**. Leave the display name empty.
2. In SimpleX, open **Settings → Migrate to another device**. Set or confirm your database passphrase and choose **Archive and upload**. Keep chat stopped there.
3. Paste your private link in Vena and select **Download archive**. Enter your database passphrase locally and choose **Check profile**. You need it each time you reopen Vena. Keep it safe.
4. Check the profile name and conversation count. **Cancel** discards the staged transfer before activation. If you cancel at this point, follow SimpleX’s cancellation flow before returning to the original client.
5. Choose **Start in Vena** only when ready to switch. From this point, leave the original chat stopped. Check old conversations and new delivery in Vena before finalizing the migration in SimpleX. Vena never deletes the source. If anything fails after activation, keep both stores intact and the source stopped.

Never share the link or passphrase. Clear the link from clipboard history. If you use a proxy or require Tor, stay with SimpleX. Vena uses direct connections and rejects unsupported network settings.

## Get started

1. Extract the entire ZIP into a folder. Leave `core` beside `Vena.exe`. Open **Vena.exe**.
2. For a new identity, choose a display name and select **Create profile**. To keep an existing identity, follow the migration instructions above instead.
3. Choose **Create invitation**, then **Copy link**. Send it privately to one person using a channel you trust. To talk to your own phone, open the link there in SimpleX. The conversation appears when the connection completes.
4. Already have an invitation, address or group link? Choose **Use a link**, paste it and select **Check link**. Review the destination and choose **Connect** or **Join group**. Some groups require approval.

Use **+** for another conversation or to create a group. Contact requests offer **Accept contact** and **Decline**. A group invitation appears as a separate chat. Select it and choose **Join group**.

### Link checks and Incognito

Checking a link can contact a relay to retrieve its profile. You review the result before sending a request. If a connection already exists, choose **Open chat** when available. Vena stops on your own link, a pending connection or a failed card verification. An unfamiliar name or photo alone cannot establish identity.

On the review screen, **Incognito** asks SimpleX to use a new random profile. To create an invitation that way, choose **+ → Incognito invitation → Create invitation**. The choice resets for the next connection. Your first message and anything else you share can still identify you.

Some links accept a first message. Leave it empty to connect without one. If the connection cannot be confirmed, check the chat list before trying again. A prepared chat may already exist.

## Group controls

- **New chat → Create group** uses your usual identity by default. Turn on **Incognito** before creating a group for a separate, random group profile. Invite others by group link. Check the name people see under **Chat details**.
- Open **Members** in the group header or press **Ctrl U**. Search by name or select someone. The list opens beside the conversation on wide windows and over it on smaller ones. **Esc** closes the current panel.
- As owner, open **Members → yourself → Group profile** to change the group picture, name, full name, short description, [welcome message](#descriptions) or suggested layout. Save one field at a time. Clear an optional text field to remove it. The layout suggestion applies to clients that support it. Vena keeps the same conversation layout.
- **Members → yourself → Group permissions** lets an owner review link requests, share recent history and manage posting, timers, deletion, signing, reports, admin support, sessions and comments. Choose a setting and press **Save for group** to apply it. A role sets the minimum for that feature. Existing limits on posting still apply. Leave seconds blank to allow disappearing messages without a default timer or comments without a closing time.
- **Members → yourself → Group commands** lets owners manage [shortcuts](#slash-commands) for members. Configure the bot’s replies separately.
- With **Joining → Review requests** on, look at the top of **Members** for new requests. Check the starting role before approval. Choose **Observer** for read-only access.
- Choose **Message** to request a private chat. Check which profile they’ll see and optionally add a first message. **Open chat** returns to an existing conversation. New requests need direct messages enabled for your group role.
- For requests from another group member, review the group and sender before selecting **Accept chat**. Your [request settings](#personal-settings) can allow automatic acceptance.
- **Invite to another group** lets you pick a group you manage. Check the destination before sending. Both groups must support this invitation and use regular memberships.
- **Starting role** defaults to Member for contact invitations, invitations through another group and join approvals. Choose it to review the available roles. Moderators can approve as Observer or Member. Granting ownership requires typing **OWNER**.
- Select yourself to leave a group. Select another member for the actions your role allows. Blocking affects the whole group. Removal keeps existing messages by default. Choose **Delete their messages → Yes** to request group-wide deletion when removing someone.
- To manage several people, choose **Members → Select**. Check names, then **Continue**. Search keeps your selections. Review the group and names before confirming. If you select both blocked and unblocked people, separate them to change blocking. **Select** appears when you can manage at least two active members.
- Administrators can use **Invite → Invite a contact** or **Invite → Group link**. Checking for a link makes no changes. Choose a role to create one. A role change applies to future joins through that link. Revoking a link leaves current members in place.

These actions use your personal SimpleX identity. Guard's Preview setting applies only to the bot. In shared mode, manage the group in SimpleX Desktop.

### Channels

Use a channel to publish posts. Anyone with its link can join. For private conversations, create a group.

1. Open **New chat → Create channel**. Enter a name. Turn on **Incognito owner** to use a random profile.
2. Choose one or more relays to deliver posts. Each receives the public profile. Check the owner and relay list, then select **Create channel**.
3. Select **Channel** in the header and check **Relays**. Choose **Refresh** to see which are active. The owner can **Add relays** if other enabled relays are available.
4. Use **Copy channel link** or [share a card](#sharing). Open a received card to check its link and choose which profile to use before joining. Observers can read posts.

**Registered name** lets you check an existing SimpleX name against the link. An owner can add or clear a claim. Clearing a claim leaves the registration in place. A successful match with a registered name still needs a live test.

Guard moderation and private group invitations are unavailable for channels. Running a channel relay requires a separate relay account.

### Guard inbox

Open a group you moderate and press **Ctrl G** or choose the shield. [Connect Guard](../../docs/guide.md#connect-vena-personal) using a private room code. This panel acts through the separate bot identity. Check the group, access level and Preview or Live label before deciding. The bot needs no connection to your personal database. Close the panel to return to your draft.

An Admin or Owner can pair with rule access, member access or both. Existing codes retain their original permissions.

- **Rules** opens categories. Choose a setting and option. For a different limit, choose **Custom**, enter a whole number in the range shown and select **Review change**. Check the group and change, then save. Preview stays in Preview. Live changes take effect immediately. Older Guard versions offer presets only. Use Guard's full editor for blocked lists and simulations.
- **Rules → Escalation** lets you edit **Default steps**, **Timing** and **Rules that count**. In **Per rule** mode, select a participating rule and choose **Steps → Custom** to give it different penalties. All rules still share one cooldown per member.
- **Members** opens a searchable list of active non-staff members. Preview shows counts and block status. Live allows public warnings, private strikes, undo, escalation resets and posting blocks. Check the group and person on the confirmation screen. Press Esc to return to chat.

## Personal settings

Select your name below the chat list or press **Ctrl + comma**. On a narrow window, open the chat list first.

- **Switch or add a profile** opens the profile list. **Ctrl Shift P** goes there directly. Choose a profile, then **Switch profile**. **Add profile** creates a new personal identity on this PC.
- **My profile** edits your picture, display name, full name, short bio and **About me**. These details are shared with contacts and groups.
- **SimpleX address** creates a reusable way for people to contact you. You can copy it, show or hide it on your profile, change how requests are handled and delete it. Hiding an address leaves existing copies usable. Deleting it keeps your existing contacts. A registered name requires prior registration for that address.
- **Requests** controls automatic acceptance of member contacts and group invitations separately. A reusable address has its own acceptance setting. Choosing **Auto** skips manual approval.

### Descriptions

Use **About me** for a longer introduction or **Welcome message** for group information. **Enter** adds a line. **Ctrl+Enter** or **Save** applies the change. Clear the field and save to remove it. **Back** discards the edit. Each editor accepts up to 8,000 UTF-8 bytes. Use SimpleX to edit longer descriptions.

To read a profile, open the chat and press **Ctrl I**. Choose **Read more** when the description spans multiple lines or does not fit. This opens a read-only view. Your draft stays in the composer.

### Pictures

Open **My profile → Profile picture** or **Group profile → Group picture**. Choose a local PNG or JPEG up to 16 MB. Check the center crop and select **Save picture**. **Back** discards the preview. To clear a picture, select **Remove picture** and confirm.

Vena sends a small square image rebuilt from pixels. The original file stays on your PC. Contacts and group members may retain previous pictures. Profiles with a badge still need SimpleX for edits.

### Switching profiles

Each profile has its own contacts and chats. Drafts stay in memory until you close Vena. Switching clears open actions, including unsent file selections. A Guard pairing is available only in its original profile and group, while the session is valid. Theme and network settings are shared across this installation.

To permanently remove an **inactive** profile, select its name, choose **Delete profile**, and type its exact name. **Delete relay queues** asks SimpleX to remove that profile’s queues on the servers. The final button deletes the profile, its local chats and associated files. Other people may keep their copies. Switch to another profile first if you want to delete the one you’re using.

### Network

**Settings → Network** applies to Personal. **Servers** lists configured messaging, file and group hosts by operator. On and Off show configuration. They do not test availability.

- **Message proxy** asks another SimpleX relay to forward outgoing messages. Check **Direct fallback** too. Allowing a direct connection can reveal your IP address to the destination. Preventing it may delay delivery.
- **Web port** selects which messaging servers use the web port. **Sessions** controls connection grouping. More connections can cost memory.
- Choose a value and select **Apply**. **Restore defaults** resets the four options. Neither action edits your server list.

Vena protects the four choices with Windows user protection in `network.prefs` and verifies them before starting chat. If Vena reports that this file cannot be restored, close the app and recover that file from your own backup. If you accept restarting with the core defaults, rename **only** `network.prefs` in `%LOCALAPPDATA%\VenaPersonal` while Vena is closed. This may enable direct connections.

### Hosting

Open **Settings → Hosting** to check a [prepared Linux server](../../hosting/README.md#prepare-one-host). Enter your SSH login, choose **Check host**, then select Messaging, Files or Guard. Review the exact host, public port or local access before installing. You can start, stop and restart each service independently. Closing Settings forgets your login. The server continues to run.

Choose [Checks](../../hosting/README.md#service-checks) on an installed service to see the port binding, restart count and any problem found. **Check host** beside one service opens its issue directly. Fix the setup on the host and choose **Refresh checks**.

For a listening Messaging or Files server, open **Private address → Check this profile**. Vena compares the complete address with the servers saved for the named Personal profile. The check leaves your settings and clipboard alone. An enabled match still needs a separate delivery test. **Copy address** includes a password. Keep it private and clear the clipboard after use.

To [back up a service](../../hosting/README.md#back-up-a-stopped-service), prepare a public encryption certificate on the host, stop the service and choose **Back up on host**. Verify the recipient fingerprint before creating the backup. Start the service separately. Copy the encrypted folder off the host and check recovery before relying on it.

After the operator [prepares the recovered files](../../hosting/README.md#restore-on-a-replacement-host), open **Hosting** on the replacement host. Choose the uninstalled service, then **Restore**. Paste the offline review code, check the details and confirm. The service stays stopped until you confirm **Start**. Keep the original offline to prevent two copies of the same identity.

When a different build is available on the server, stop and back up the service before choosing **Update**. **Prepare update** leaves the new version stopped. Review **Start** separately. [Roll back](../../hosting/README.md#update-or-roll-back) selects the previous version and keeps the current data. After activation, rollback requires compatible storage formats.

## Conversations

- Press **Enter** to send a message. If [command suggestions](#slash-commands) are open, Enter inserts the selected command first. A message can be queued before the recipient is reachable. The status beside your name comes from the SimpleX engine. A receipt is not proof someone read the text.
- Nearby messages from the same sender share a header. Hover over a grouped message to see its time and actions. Date dividers use your local time.
- Hover to reply, toggle a heart or edit your own text. Right-click a message or choose **…** to react, copy text or open **Message details**. A highlighted reaction is yours. Select it again to remove it.
- **Shift F10** opens the menu for the latest available message. Use the arrow keys and **Enter** for the menu actions. **Esc** closes it and keeps your draft.
- Open **Message details → Delivery** and choose **Refresh** for the latest status. **Sent** means SimpleX sent it. **Received** means a receipt arrived. Whether the person read it is unknown. **Read here** and **Unread here** refer to your own chat.
- When available, the same view shows individual group members, proxy use and file servers. For forwarded messages, choose **Delivery & source**. SimpleX can withhold the original source. **Back** returns to the same edit.
- **Message details** also shows previous versions. **Delete for me** clears your copy. For eligible posts by other group members, **Moderate** uses your personal role.
- **Delete message** asks SimpleX to remove your post for everyone. Check the preview and click **Delete for everyone** to confirm. Recipients may keep copies.
- To apply one of these actions to several messages, choose **Select more** in the confirmation. Check the nearby messages, choose **Review** and confirm. **Back** changes the selection. Vena checks the messages and permissions again before submitting.
- Press **Ctrl K** to find a chat. In **Recent**, type **@** for direct chats or **#** for groups and channels. Add part of a name, use the arrows and press **Enter**. Personal also has **Contacts** and **Groups** tabs.
- **Ctrl Up** and **Ctrl Down** switch chats. **Ctrl End** returns to the latest post.
- Group initials on the left open a group directly. Hover to see its name and unread count. Scroll over the initials to see more groups. **Ctrl Shift Up** and **Ctrl Shift Down** cycle through groups. **Ctrl 1**, **Ctrl 2** and **Ctrl 3** show all chats, direct messages and groups respectively.
- **Ctrl F** instantly filters loaded messages, filenames and card names. Type to filter, move with the arrow keys or wheel and press **Enter** to open. In standalone Personal, choose **Search entire chat** for text in the chat's locally stored history. If there are no matches on this page, **Enter** also starts that search. Use **Older** and **Newer** for more results. Opening a result highlights it in context.
- Open a chat at its first unread message, marked **NEW**. A caught-up chat opens at the latest 70 items. Scroll up for earlier messages, scroll down to continue or choose **Jump to latest**. Personal keeps up to 141 items on the current page. Sending a new post returns to recent messages. Shared windows retain the 700-item limit.
- Switching conversations preserves drafts during the session. Closing the application discards unsent drafts.
- **Ctrl L** changes the theme. On a narrow window, use the upper-left menu to open the chat list. **Refresh** reloads the active view and chat list.
- In Personal, visible messages in a focused chat can be marked read as you scroll, including older pages. Jumping past unseen posts can leave an unread badge. Reopen the chat to find them. SimpleX settings can allow receipts. The view is read-only when your group role prevents posting.

### Send with a timer

In a regular group with timed messages enabled, or when both sides of a direct chat allow them, write a message and choose **+ → Send with timer**. Choose **1 min**, **5 min**, **1 hr** or **1 day**, review the draft and click **Send with timer**. This applies to one text message or reply. The next message uses the chat’s usual setting.

The timer label shows the original duration. A recipient may read it later or keep a copy. If the app says **Timer unconfirmed**, treat the message as sent and check it before taking further action.

### Mention a member

In a regular group, type **@** and part of a name. Click a member or use the arrows and **Enter** or **Tab**. Review the draft before sending. **Esc** keeps the text without selecting anyone.

Choose members before attaching a file to include them in its caption. Vena checks the chosen identities again before sending. Messages that mention you have a colored edge. The chat list shows unread mentions.

### Slash commands

Type **/** in the message box or choose **+ → Commands** in an empty draft. The list only appears when a group or contact offers commands. Type part of a command or its label to narrow the list. Use the arrow keys and **Enter**, or click a suggestion, to insert it.

Review the text and replace any hints such as `<question>`. Press **Enter** again to send. **Esc** hides suggestions and keeps what you typed. A command is a normal message visible to the chat. A bot needs to be present and configured to answer it.

As an owner, open **Members → yourself → Group commands**. Choose **Add command**, give it a label like **Group rules** and enter `/rules`. If the command needs an argument, add a hint like `<topic>`. **Tab** moves between fields. **Save for group** or **Ctrl+Enter** publishes that change.

Use **Add submenu** to group related shortcuts. Open the submenu to add commands inside it. **Edit menu** lets you rename it, change its position or remove it. Removing a submenu removes all its shortcuts after confirmation. Previously sent messages and bot replies are unaffected.

### Chat details

Choose the chat title or press **Ctrl I**. A direct chat shows the profile they see, groups in common and connection details.

- **+ Note** adds a private reminder to a contact or group. Choose **View note** to edit it. Clear the field and select **Remove note** to delete it. Notes are one line, up to 240 characters. They stay in the local SimpleX database and can travel with backups and migrations. Anyone with access to that profile may see them.
- **Chat permissions** changes one contact at a time. **Default** follows your profile. **Mutual** allows a feature if the other person also allows it. **Always** lets them use it independently where supported. **Never** denies it. The editor shows who can currently use each feature. These permissions apply in SimpleX even for tools Vena cannot use yet, such as calls.
- **Manage chat → Clear chat** erases local messages and files. Find the person again under **Ctrl K → Contacts**. **Remove contact** disconnects and keeps read-only history. **Delete both** removes the contact and local chat. Notification is optional.
- After leaving a group, **Delete local history** removes your local copy. An active owner's **End group** affects everyone. Check the group name, type `DELETE` and choose **End group for everyone** only if you mean to close the group.

### Sharing

Open **+** beside the message field or press **Ctrl Shift A**. Use the arrow keys and Enter to choose an option.

- **Share my address** prepares your personal profile and reusable SimpleX address. If there’s no short address, open **Address settings** to check it.
- **Share channel** appears when another channel is available. If other public groups are available the label is **Share public chat**. Search by name. Private groups never appear here.
- Check the destination and select **Send card**. Your draft stays in the composer. Opening a card in the conversation lets you inspect the link before connecting.

### Files

- Select **+ → Upload a file** beside the message field or press **Ctrl O**. Choose a local file, check the chat and caption, then select **Send file**. Vena prepares an encrypted copy and leaves the original alone.
- Select an incoming file to review the offer. **Download** connects to the sender's file service, which may see your IP address. Vena keeps the download encrypted. It never launches the file.
- **Save a copy** writes an unencrypted file. Choose a new name on a local NTFS drive outside Vena's profile. Existing files stay intact.
- During a transfer, select the file to see whether cancellation is available. On a completed XFTP upload, **Stop sharing** asks SimpleX to remove the upload. Recipients can keep copies they already saved.

## Profile and privacy

Profiles share a database on this PC. A new database uses a random key protected by the current Windows account through [Windows Data Protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata). An imported database keeps its original passphrase, including for profiles you add later. Vena checks it before each launch. Neither mode locks automatically after opening. Anyone with access to an open Vena window can switch between visible profiles. Protect your Windows session.

Storage is in `%LOCALAPPDATA%\VenaPersonal`. A successful transfer installs the database pair and supported files together in `Migrated`. The transfer worker uses a fresh temporary folder and requests no schema upgrades or downgrades. Treat any leftover `Move-` folders after a crash as sensitive. Files in the archive may include readable attachments. Do not rename, copy or remove individual database or key files.

Only one Vena instance can open this database. The client uses the bundled SimpleX engine and its relay defaults. Closing the window shuts down the worker and the store. Allow it to finish before reopening. Use only your own personal transfer link. Vena never needs a path to Desktop or Guard.

## Current scope

This unsigned local preview supports multiple visible personal profiles, text and individual file transfers. The initial migration still requires one visible profile. Hidden profiles, phone linking, a backup wizard, calling, OS notifications and complete group administration remain open. Inline media and some system messages are omitted or reduced to labels. Check [migration tests and limits](MIGRATION.md) and the [earlier measurements](RESULTS.md).

## Build from source

Use Windows x64 with Blood 0.0.23, LLVM Clang 21.1.1, the MSVC x64 build tools and Windows SDK. Running the app requires the Visual C++ x64 runtime. The [build script](build.ps1) checks its dependency hashes and assembles only the personal target in a new temporary directory. It does not access user profiles.

- [SimpleX core 7.1.7.0](https://github.com/simplex-chat/simplex-chat-libs/releases/tag/core-7.1.7.0) for Windows x86_64, SQLite. Use the two DLLs in the `libs` folder of `simplex-chat-libs-windows-x86_64.zip`. The pinned archive SHA-256 is `1ca28b1a10e92e744494fc1cfe0e5228ff80880c692103dbdfa78181f0b61452`.
- [yyjson 0.12.0](https://github.com/ibireme/yyjson/releases/tag/0.12.0) with `src/yyjson.c`, `src/yyjson.h` and its MIT `LICENSE` in one directory.
- [miniz 3.1.2](https://github.com/richgel999/miniz/releases/tag/3.1.2) from the packaged `miniz-3.1.2.zip`. Keep `miniz.c`, `miniz.h` and `LICENSE` in one directory.
- Run the following from the extracted build with Blood and Clang available on PATH.

```powershell
$env:BLOOD_CC = (Get-Command clang.exe).Source
.\source\live\build.ps1 -CoreDirectory .\core -JsonDirectory .\source\yyjson -ArchiveDirectory .\source\miniz -OutputDirectory .\rebuilt
```

The personal client is AGPL-3.0-only. The Windows archive includes the client build sources, core binaries, yyjson, miniz and dependency notices. See the [matching repository](https://github.com/sato942/vena/tree/v0.3.0-beta.1), [SimpleX source and build scripts](https://github.com/simplex-chat/simplex-chat/tree/b6618daab388742420c41301f1fab0ece05278ed), [core manifest](https://github.com/simplex-chat/simplex-chat-libs/blob/core-7.1.7.0/releases.toml), [OpenSSL 3.0.15](https://github.com/openssl/openssl/tree/openssl-3.0.15) and [Blood 0.0.23](https://github.com/anomalyco/blood/tree/v0.0.23).

From this directory, run `python -B lab/move.py PATH_TO_CORE PATH_TO_YYJSON PATH_TO_MINIZ --people` to build a separate, hidden test client. It uses a fresh disposable store and checks both themes, finding yourself, preserving a draft, renaming a group, refusing an outdated confirmation and leaving. Replace `--people` with `--people-network` to also exercise links, an invitation between two disposable profiles, role changes, blocking, unblocking and removal. That option makes real relay connections. Omitting the flag runs the separate [migration test](MIGRATION.md).

Use `--profiles` for [profile switching](RESULTS.md#profiles), draft isolation, deletion and restart with disposable stores.

Use `--history` for [history paging](RESULTS.md#history-paging) in a new group with no other members. The fixture writes 770 posts, moves in both directions and sends a draft from an older page.

Use `--unread-network` to open a backlog of 76 direct messages exchanged between disposable profiles on real relays. Use `--read-bench` to compare badge refresh costs in a temporary store with up to 120 groups. See [unread checks](RESULTS.md#unread-messages).

Use `--members-network` for [member contacts](RESULTS.md#member-contacts) in both directions, cross-group invitations and a change to the direct message policy. Each direction creates a fresh pair of profiles on real relays.

Use `--admission-network` for [owner approval](RESULTS.md#group-permissions) over real relays. A disposable second profile follows the lab group link and checks its role after admission.

Use `--bulk-network` for [multi-member actions](RESULTS.md#starting-roles-and-removal). Each run creates one temporary owner and two temporary members over real relays. The group and all actions stay within that fixture.

Use `--mentions-network` to check [mentions](RESULTS.md#group-mentions) between three temporary profiles, including a generated file with a caption.

Use `--posts-network` for [multi-message actions](RESULTS.md#multi-message-actions) between two temporary profiles. This fixture edits a selected post before confirmation and checks which messages remain on the other profile.

Use `--timers-network` to verify [one-message timers](RESULTS.md#message-timers) with two temporary group members. `--expiry-network` also reads one reply on the receiving profile and waits for it to expire.

Use `--files-network` for [file transfers](RESULTS.md#file-transfers) between two disposable profiles. The lab supplies its own paths and sends random bytes over real relays.

Use `--channels-network` for [channel and card delivery](RESULTS.md#channels). It makes real network connections. The test creates two temporary channel relay identities and three temporary users per case. No external channel links, existing profiles or clipboard access are needed.

Use `--guard-network` in the combined repository to test the room inbox over loopback. Install Guard's Python requirements first and set `SIMPLEX_LIBS_DIR` to the directory of the Guard SDK's core DLLs (7.1.3.0). Keep `PATH_TO_CORE` on 7.1.7.0 for Personal. The test creates temporary profiles and groups on real relays. It leaves Guard in Preview and uses synthetic review data.

The separate `--guard-actions-network` test also enables Live in one newly created disposable group. It sends a real group warning, records a strike, blocks posting, lifts the block and changes and restores group permissions. See [the results](RESULTS.md#guard-room-inbox).
