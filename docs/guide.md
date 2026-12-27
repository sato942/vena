# Vena Guard user guide

[Installation](install.md) · [Pair a device](install.md#use-another-device) · [Permissions](#which-role-does-vena-need) · [Group settings](#group-settings) · [Rules](#rules) · [Local data](#local-data)

## Open the inbox

Open **Vena** or **Start Vena.cmd** for a Windows source installation. Docker users can open the [local inbox](http://127.0.0.1:18473/) and sign in. Closing the browser leaves the bot running. To stop it, choose **Settings → Quit Vena** on the host or run `docker compose stop`.

On a first launch, try the sample groups. Open **Rules**, choose **Coffee Club**, save a blocked phrase and select **Test rules**. You can also practice actions on fictional members. Demo changes disappear on reset, connection or exit.

Vena follows your device’s theme until you use the sun or moon button next to Settings. Your browser remembers your choice.

## Connect to SimpleX

1. Choose **Connect SimpleX → Start in preview**. On first setup, the bot creates a separate SimpleX profile named **Vena Guard** with the vermilion V. It has no public address. Existing bots keep their SimpleX name and picture, including profiles named Rook.
2. In settings, create a one-time link. Open it in your own SimpleX app using the profile that manages the group. Keep the link private.
3. Invite the bot shown in Settings to a regular group from SimpleX. In Vena settings, choose **Join group** for that invitation. Refresh if needed. Start with **Moderator** for spam moderation. You can also use **Settings → Create group** to create an empty SimpleX group owned by Vena. This requires confirmation and starts in Preview.
4. Stay in **Preview**. Pick your group in **Rules** and try **Test rules**. New matches appear in **Inbox**. **Why flagged** explains what Live would do. To receive a generic reminder, choose your own contact under **Private alerts**. Vena sends at most one per minute. Leave private alerts, daily summaries and automatic replies off for a silent trial.
5. When ready, choose **Enable live** for one group in **Settings**. Review the automatic removals and confirm. **Turn off** returns that group to Preview. Restarting turns off Live, automatic replies, private alerts and daily summaries. Docker and `--connect` reconnect in Preview. Otherwise, choose **Connect SimpleX** to reconnect.

Start with a private test group. Vena sees messages received by its own profile. It does not scan old conversations on startup. The interface shows local SDK state. It cannot prove delivery to every group device.

## Guard network

Open **SimpleX settings → Network** to see the bot’s saved servers. Expand **Messages**, **Files** or **Channel relays**. Each entry shows the first host and whether it is enabled. **Custom** marks a server added outside the defaults. A disabled operator turns off its servers.

**Refresh** reads this bot’s settings again. It sends no test traffic and changes no settings. Enabled servers may be offline. Passwords, fingerprints and alternate addresses stay out of the page. Check the servers used by your chat profile separately in Vena Personal.

## Connect Vena Personal

The current source builds of Guard and Vena Personal support a group inbox in the Windows client. Older Rook releases and shared Desktop windows do not offer this connection. Both the bot and the person using Vena need an active Moderator, Admin or Owner role in the same regular group.

1. In Guard's local **SimpleX settings**, expand **Connect Vena Personal**. Check the group name and number. Choose the access you want to grant.

   | Access | What the recipient can do |
   | --- | --- |
   | Read only | See pending reviews in this group. |
   | Keep posts and remove in Live | Close eligible reviews in Preview or Live. Remove posts in Live. |
   | Review and edit rules | Review posts and change rules. Requires Admin or Owner. |
   | Review and manage members | Review posts, see member records and take member actions in Live. Requires Admin or Owner. |
   | Review, rules and members | Use both sets of controls. Requires Admin or Owner. |

2. Select **This PC** or, if configured, **Remote HTTPS**. Choose **Create code** and copy it privately. Use a code only from a Guard you trust. It expires in five minutes. Anyone holding the code may try to redeem it, so never post it in a chat. Clear it from clipboard history.
3. In the matching Vena Personal group, select the shield or press **Ctrl G**. Paste the code and choose **Connect**. Use **Refresh** to see changes, **Previous** and **Next** to move between reviews, and **Esc** to return to your draft.

With rule access, choose **Rules** and a category. Select an option to see its effect before saving. For numeric settings, **Custom** lets you enter a whole number in the range shown. For example, open **New members → Wait before posting → Custom**, enter **17** and select **Review change**. The next screen shows the current and proposed wait. Only the final save changes Guard.

Changes apply to the displayed group and reset recent spam counts. Live changes take effect immediately. If a role, rule or Live session changes, reopen the rules. Older Guard versions offer preset numbers only. Use Guard's full editor for lists and simulations.

In Personal, use **Rules → Escalation → Default steps** to set the three penalties. **Rules that count** lists eligible Warn and Remove rules. To give links a different penalty, set **Count offenses → Per rule**, turn on counting for **All links** and choose **Steps → Custom**. Change the second offense there. **Timing** controls the shared cooldown and expiration. You can set up steps before turning on escalation.

With member access, choose **Members** in the shield and find someone by name. Staff are protected. Preview shows their record only. In Live, check the group and member before you confirm. **Warn in group** posts a public mention from Guard. Adding a strike is private. You can undo a warning or strike, reset escalation across rules, block posting for a duration or until lifted, and lift a regular Guard block. Undoing a warning leaves the original post in place. Handle name restrictions in Guard and blocks set outside Guard in SimpleX.

Each code replaces that group’s previous connection. **Disconnect** in Guard cancels any unused code and revokes current access. The connection also ends on Guard restart or after 12 hours. Personal forgets its session when closed. A lost connection leaves the bot running independently. If a decision is unconfirmed, check Guard before submitting it again.

This is separate from full administrator device pairing. Room codes cannot open another group's inbox, switch Live on or off, view private alerts or operate the host. Treat the code as a credential. The role check uses the supplied member identifier and the current group roster. It does not prove who holds the code.

## Which role does Vena need?

Check **Settings → Groups** for Vena’s role in each group. After changing it in SimpleX, use **Check role** or **Settings → Refresh**. Vena cannot promote itself. Keep a trusted human Owner.

| Vena’s role | What works |
| --- | --- |
| Member | Review matches, configure rules and test in Preview. If Vena can post, it can also answer commands when enabled. |
| Moderator | Receive member reports. Enable Live for manual or automatic removal, warnings, private strikes and posting bans. |
| Admin | Also set a posting wait, manage invitations and group links, decline requests, change roles and remove members. |
| Owner | Also change the group profile, admission, permissions and preferences, grant ownership or delete the group for everyone. |

Moderators can also approve join requests. Vena requires Live for member actions, including private strikes, and changes to existing SimpleX groups. Below Moderator, Live switches off for that group. Restoring access leaves Live off until you enable it again.

## Choosing a group

**Inbox** and **Activity** share a filter. Choose **All groups** or one group. Each post and activity entry names its group.

**Messages**, **Group**, **Rules** and **Members** work on one group at a time. From **All groups**, pick a group first. If you’ve joined just one group or filtered to a specific group, Vena opens it directly. Check the name in the heading. **Switch group** changes the group for these four tabs and leaves your inbox filter alone.

## Group settings

Use **Group** for SimpleX settings and **Rules** for Vena’s moderation filters. For example, turning off files in **Group** applies a SimpleX permission. Selecting **Review** in **Rules** keeps attachments available and brings them to the inbox.

Open a section to read the current values from Vena’s SimpleX profile. Reopen it to pick up recent changes. Vena rechecks the group, role and relevant fields before saving. If the data changed, reopen the section. Changes made in SimpleX may take time to reach Vena. A local confirmation cannot guarantee remote delivery.

| Section | Controls |
| --- | --- |
| Profile & welcome | Name, full name, short description, welcome message, photo and group chat layout |
| Permissions | Direct messages, voice, files and media, SimpleX links, disappearing messages, deletion for everyone, reactions, signing, reports, chats with admins, sessions and comments |
| Joining & history | Review new members joining by link and share recent history |
| Manage members | Requests, invitations, roles, hide for Vena, block or unblock for everyone, remove with or without messages |
| Invite someone | Select up to 50 contacts or eligible members of another group that allows direct messages |
| Group link | Create, copy, shorten, share, save a QR code, change the initial role or revoke Vena’s own invitation link |
| Vena preferences | Set up **Automatic replies** separately from Live. Choose how long Vena keeps messages or clear Vena’s history for this group. Other members keep their messages. |
| Advanced → For Vena | Notifications, delivery receipts, favorites, private group nicknames, chat lists and appearance. Private review alerts are separate. |
| Advanced → For the whole group | **Command menu** lets an Owner set up buttons for members. For example, a **Group rules** button can send `/rules` in the group. Choose **Generate from replies** for a draft using Vena’s enabled commands. Review it before replacing existing buttons. |
| Leave or delete | Leave as Vena or delete the group for everyone as Owner |

**Preview** allows inspection and simulation. **Live** also activates group removal rules and resumes posting-ban timers. Review those rules before enabling Live. Vena asks for a typed confirmation for granting Owner, changing an Owner’s access, removing someone with their posts, revoking links, clearing the chat, leaving or deleting.

This integration targets ordinary SimpleX groups. Channels, business chats and other profiles’ device settings, contacts, invitation links and wallpaper files remain separate. Local changes affect the bot profile only. Changing retention or clearing its chat can remove originals needed for pending reviews. Group deletion is irreversible. A posting ban hides posts while the member stays. Removal does not impose a timed rejoin restriction.

**Permissions** shows the settings available for your group. Changes require Live and Owner. Pick the lowest role allowed to use a feature. Other group restrictions still apply. **Sessions and comments** lets you choose who can start sessions and how long comments stay open. Choose **On, no default timer** to allow disappearing messages without setting a group timer.

Receipts are unavailable over the client’s 20-member limit. Choose **Advanced → Chat appearance → Custom** to change profile colors or upload a wallpaper. Vena uses a warm monochrome copy in the profile’s `wallpapers/` folder. Old copies can remain there after replacement. Changes to chat list names, order or deletion apply across Vena’s profile.

In Settings you can also create an incognito group, decline an invitation, check a group link before joining, or delete the local conversation for a past group. These setup actions are separate from moderation. Joining or creating a group starts it in Preview. Deleting the group can also remove Vena’s local conversation. **Save text copy** in the deletion dialog downloads available message text first, excluding files, deleted posts, reports and support chats. Check the file before deleting.

## Messages and Inbox

- **Messages** searches one group’s local history. Choose a post for details and available edits. Use **More** to refresh. With Live enabled, you can also change read status or select up to 50 posts. A moderator can remove eligible posts by members with their role or a lower one. Staff posts require typed confirmation. Automatic rules still skip staff. The confirmation explains whether removal marks a post as deleted or requests full deletion.
- **Inbox → Reports** searches open SimpleX reports, including those outside the local review window. Open the original to moderate it, or archive the report for Vena or all moderators. Closing only a local review leaves the SimpleX report open.
- **Inbox → Requests** opens pending applications. Moderators can speak with applicants and approve them as Member or Observer. Declining requires Admin.
- **Inbox → Support** shows member conversations with moderators. These replies are shared with group staff. Use **Profile & messages → Direct message** for a separate conversation with one contact. Sending the first message can require a contact invitation.
- **Group → Manage members** offers selection for blocking, unblocking, role changes and removal. Admins can remove messages of former members while SimpleX still has the member record. Open a profile for connection diagnostics and code verification. Compare codes with the person independently.

History and private conversations load on demand. Opening them in Preview does not send a reply or mark them read. Changes to the group, manual replies and moderation actions require Live. Private notes, trust settings, setup and automatic replies work independently.

## Automatic replies

Vena includes a source link with the default and custom `/help` replies. **Test reply** shows the full text without sending a message. Disabling `/help` or turning off replies stops those responses. The bot’s profile and **Settings → Source code** also show where to find the source.

Choose **Group → Automatic replies**. Set the text for `/rules`, `/faq`, `/links` or `/admins`, or choose **Add command**. The default `/help` lists enabled commands. Leave its reply blank to keep the automatic list. **Test reply** shows the output locally. Save each command, then choose **Turn replies on** to let Vena answer publicly in that group. Turning off Live leaves replies unchanged.

Vena matches a complete command in a fresh group text message. It ignores private chats, quotes, forwarded posts, edits and its own messages. It limits replies to one per member every 10 seconds and one per group every two seconds. It skips commands flagged by moderation. Typed commands work without publishing buttons. Publishing or updating the shared SimpleX menu requires Owner and Live.

**Settings → Daily summary** previews the past 24 hours across groups. Choose a private alert contact first. The optional summary uses the time zone of the computer or container running Vena and contains counts only. Changing or disabling the alert contact turns off delivery.

## Rules

Choose a group and open a rule. **Off** ignores that check. **Review** sends matches to the Inbox. **Test rules** shows the planned action without sending anything. Preview cases never get removed automatically.

Post rules use the same [actions](#actions). Choose **Remove + Block** to reveal the duration. Checks in the same panel share that duration. Different panels can use different durations. Reports from members always require a human decision.

| Rule | What it checks |
| --- | --- |
| Blocked words | Whole words or phrases in text, captions and filenames. Ignores case. [Disguised spellings](#disguised-spellings) go to review by default. |
| Links & domains | Choose separate actions for **All links**, **Suspicious links** and **Blocked domains**. Add exceptions under **Allowed domains**. |
| Spam protection | Set speed and repeat limits, or review matching posts from different members. |
| New members | Allow posts immediately or set a read-only wait in minutes, hours or days. Requires Admin and Live. |
| [Name protection](#name-protection) | Staff names and names you reserve. Lookalikes go to review by default. |
| Images & files | Set actions for images, other attachments and files matching a restricted extension or size. **File type & size limits** contains the optional limits. Vena checks metadata without downloading files. |
| Raid protection | Temporarily require approval for link joins or extend posting waits. |
| Escalation | Choose which rules count, set each penalty and test it. Warnings and strikes have a separate expiry. |

**Presets & copy** previews the changes before applying them. Relaxed, Balanced and Strict change limits and repeat actions. They preserve raid protection, posting waits, lists, file settings and escalation. Custom keeps the current rules for editing. Copying from another group replaces all moderation rules, including raid protection. It leaves member records and replies separate. **What will Vena do?** explains active filters.

### Raid protection

Open **Rules → Raid protection**. Set a join count, time window and protection duration. The summary shows what will change. Open **Advanced settings** to adjust approval, posting waits and alerts. For example, 8 distinct joins in 60 seconds can start 30 minutes of protection. Choose **Activate now** for a manual start. Select the active banner to see the time left or **End now**. New joins do not reset the countdown.

- **Approval for link joins** requires Owner. During protection, subsequent group-link joins go to **Inbox → Requests**. Existing approvals and later manual changes stay in place. Ending protection never approves pending requests automatically.
- **Posting wait** requires Admin. A longer wait applies to new Members and extends active Vena waits for the arrivals that triggered the surge. Ending protection removes the extra time. The normal wait still counts from when each person joined.
- **Private alerts** use the contact in Settings and share the one-minute alert limit. No automatic bans, mass removals or link revocations occur.

Keep Vena connected and Live. After a restart, enable Live to resume an active timer or restore expired settings. Check Activity if SimpleX cannot confirm an approval change. Older raid filters no longer apply a second action to links or files. Existing surge triggers keep notification-only behavior until you select admission or posting changes.

### Spam protection

Open **Rules → Spam protection**. The first three checks count each member separately and let you choose a message count, an action and a 1–300 second window. Coordinated spam compares posts from different members in the same group. If multiple rules match, the strongest action wins.

| Check | When it acts |
| --- | --- |
| Message speed | **Allow up to** 2 in 5 seconds means the third message triggers the action, even if every message is different. Choose 1–200. |
| Identical messages | **Trigger at** 4 in 30 seconds means the fourth copy triggers the action. Choose 2–20. Set separate actions for links and plain text. Text without a link requires at least 20 characters. Removal can include earlier matching copies. |
| Similar messages | **Trigger at** 3 in 60 seconds checks for small wording changes. Choose 2–20. Vena compares recent messages of at least 20 normalized characters and acts on the newest one. This check starts off. |
| Coordinated spam | Three different members share a matching link or similar text in one minute. Vena checks up to 80 recent posts and sends the newest match to review. Plain text needs 20 characters. This works independently of raid protection. |

### New members

In **Rules → New members**, choose **After a waiting period**, enter a duration up to 30 days and select **Apply live**. Saving here replaces any older new-member link and attachment filters. Changes apply to future joins. In **Members**, select someone to see the time left or choose **Allow posting now**.

Vena temporarily changes new Members to Observers when it sees them join in Live. Existing members, staff, people who joined as Observers and members exempt from the wait keep their roles. A message can appear before the role change reaches everyone. Vena tries to remove posts received during the wait without warnings, strikes or escalation. Normal message rules apply afterward. Name protection runs separately.

Keep Vena connected and Live. Waits survive restarts, but restoring posting access requires Live. Vena checks the member and role again before restoring Member. A later role change takes priority. If Vena cannot confirm the change, check **Activity** and the member’s role in SimpleX.

### Several messages at once

Vena issues **one automatic warning or strike per member per group every 30 seconds**. They share the same limit. A new match during those 30 seconds does not restart the timer. Vena still removes every message selected for removal and can block posting immediately. A **Warn** rule alone leaves messages in place. Manual actions stay independent.

For example, ten posts matching **Remove + Strike** in a few seconds appear in **Activity** as **10 messages removed · 1 strike**. Open **Details** for the messages and matched rules. Only confirmed actions count. If a warning times out, Vena waits the same 30 seconds before trying another warning or strike because the first one may have reached the group.

### Escalation

Turn on **Rules → Escalation**. Under a post rule set to **Warn** or **Remove**, choose **Count toward escalation**. You can also change the same selection under **Escalation → Rules that count**.

- **Warn** keeps the message. Leave the box unchecked for a public reminder only. Check it to use the next escalation step instead. A posting block replaces the warning for that offense.
- **Remove** counts by default, once SimpleX confirms removal. Uncheck the box to remove messages without adding offenses.

Choose **Count offenses** for this group. Both modes use one cooldown per member and the same offense expiry.

| Mode | With a link warning followed by a speed violation after the cooldown |
| --- | --- |
| **Shared** (default) | All selected rules use one count. The speed violation gets the second penalty. |
| **Per rule** | Each rule has its own count and can have its own penalties. The first speed violation gets the first speed penalty. Another link can still trigger the second link penalty. |

**Custom steps** are optional in **Per rule**. Open **Rules that count**, choose **Steps** beside a checked rule, then select **Custom**. Choose the first, second, and third or later penalties. You can also do this below **Count toward escalation** when editing a rule. A **Custom** label marks rules with their own steps.

For stricter links, keep the group defaults at **Warn publicly → Block for 1 hour → Block for 1 day**. Set **Message speed** to **Custom → Warn publicly → Warn publicly → Block for 5 minutes**. Compare them in **Test escalation** before saving.

**Use group defaults** removes a rule’s custom steps. **Shared** uses the group defaults for every rule and keeps custom steps for the next time you select **Per rule**.

Switching modes keeps active offenses and posting blocks. Shared combines unexpired offenses. Per rule uses the rule recorded with each offense. Older offenses without a recorded rule count only in Shared.

Only the winning rule can count. Manual actions, posting waits, reviews and combined actions never add offenses.

For example, set **Links & domains → All links** to **Warn**, check **Count toward escalation**, and choose **Warn publicly → Block for 1 hour → Block for 1 day**. Starting at zero, the first link earns a warning. A second link after the cooldown blocks posting for an hour. Another link after the block ends can trigger the one-day block if both earlier offenses still count. A stronger spam rule can still remove a message.

Choose a public warning, a private strike or a timed posting block for each offense. The third action applies to later offenses too. **Repeat second** uses the second action and its duration. **Remove member** is available for the third and later offenses and requires Admin.

- **Count once every** limits how often one member can advance in one group. With 30 seconds selected, ten posts removed in five seconds count once. Extra posts do not restart the timer. An unconfirmed or suppressed warning or strike does not advance the member.
- **Forget each offense after** controls how long each offense affects the next penalty. **Warnings & strikes** controls their separate counts. Choose **Never** to keep a count until you reset it.
- **Test escalation** uses the choices shown on screen, even before saving or enabling escalation. Choose **Two different rules** to compare modes. The test starts with zero offenses and spaces separate offenses past any posting block and cooldown. No test calls SimpleX or changes member records.
- **Members** shows the offense count and next action, separately for each rule when selected. **Reset escalation** clears all of that member’s offenses in this group. Active posting blocks, warnings and strikes stay in place.

Age limits expire each warning, strike and step separately, even in Preview. Older counts without timestamps start aging at upgrade. Expiring a count does not erase a sent warning or lift a ban.

### When rules overlap

Vena checks all applicable post rules together and chooses one action per message. From strongest to weakest, the order is **Remove + Block**, **Remove + Strike**, **Remove + Warn**, **Remove**, **Warn**, then **Review**. The longer block wins a tie. **Until lifted** outranks every timed block. With the same action and duration, a repeated-post match keeps the copies together. Other ties keep the first matching rule.

In **Inbox** or **Activity**, open the rule count to see the winning rule first and every other match below it. The details show the rules at the time of the match. The status on the card shows what actually happened. Confirmed combined actions share one card. An unconfirmed follow-up has its own warning in **Activity**. In **Test rules**, the result shows the latest match in your sample.

Saving rules or changing mode resets the rate and repetition counters.

### Links & domains

- **All links** starts off. Choose **Review** to flag links, including bare domains and SimpleX invitations. Vena checks the message and its link targets without opening any site.
- **Suspicious links** checks for scam phrases alongside links, such as “claim your prize.” Choose a stronger action here if ordinary links only need review.
- **Blocked domains** applies the chosen action to listed sites. If you previously enabled **Restrict all other sites**, that setting is preserved under **Also restrict sites outside the allowed list**.
- **Allowed domains** skips link checks when every link in the message is allowed. Both lists include subdomains. A blocked subdomain takes priority over an allowed parent. New member restrictions, raid protection and other independent rules still apply.

To allow links only to certain sites, list them under **Allowed domains** and set **All links** to the action you want for other links. Test an allowed site and an outside site in **Test rules** before enabling Live.

### Disguised spellings

Under **Blocked words** and **Name protection**, choose separate actions for **Exact match** and **Disguised spelling**. Each group has its own settings. If you used **Enforce** before, its previous action is selected for you. You can change either action independently.

For example, Vena can recognize `T.4.v.r.0.$` as `Tavros`. It checks common symbols, digits, styling, invisible characters and inserted separators. It treats lookalike letters from other alphabets, accents and extra repeated letters as uncertain. Added numbers or titles such as `Tavros123` and `Tavros Official` are clues for names only. Short or ambiguous spellings can be skipped or sent to review to avoid mistakes.

Uncertain disguises go to review whenever that check is enabled.

### Actions

| Action | What happens in Live |
| --- | --- |
| Off | Ignore this kind of match. |
| Review | Send the match to the Inbox. This is the default for disguised spellings. |
| Warn | Keep the message. Send a public reminder or, when selected, apply the next escalation step. |
| Remove | Remove the message, then apply the next escalation step if selected. |
| Remove + Warn | Remove the message, then warn publicly. |
| Remove + Strike | Remove the message, then add a private strike. |
| Remove + Block | Remove the message, then restrict posting for the selected duration. |
| Block posting | Restrict posting for a name conflict. |
| Warn then block | Give the member time to rename before blocking posts. |
| Remove member | Remove the member for a name conflict. Keep past messages. Requires Admin. |

Preview never acts on a match. Use **Test rules** to see the result without sending anything. For combined actions, Vena waits for SimpleX to confirm removal before the second step. If that step fails, check **Activity** before retrying.

### Name protection

Open **Rules → Name protection** for one group. Vena protects the current display names of owners, admins and moderators by default, including its own when it holds one of these roles. Staff are exempt. Add other names such as `Support` on separate lines. To turn protection off, clear the list and uncheck **Protect staff names**.

Use **Test rules → Member name** to try a spelling as a new member. Nothing is sent or saved. Vena checks the SimpleX profile name. It ignores private nicknames and suffixes added by your client.

- **Preview** sends matches to the Inbox. Join requests show a warning before approval.
- **Live** defaults to blocking posts for new exact matches on join or rename until the member chooses an acceptable name. Warnings and blocks require Moderator. Removal requires Admin.
- **Lookalikes** use your [disguised spelling setting](#disguised-spellings). A similar name alone cannot prove identity.

Vena checks existing members on connection, refresh and rule changes, and checks again every five minutes. These checks and switching to Live never trigger retroactive penalties. Vena cannot force anyone to rename their profile.

**Warn then block** gives the member 10 minutes by default. A public warning starts the clock. If the 30-second limit prevents a warning, the name goes to **Inbox** for review and no deadline starts. Find an active deadline in **Inbox** and choose **Cancel block** to stop it. Vena checks the name and membership again before blocking. Changing the name rule, leaving Live or restarting cancels pending deadlines.

**Until renamed** lets Vena lift its own name block when it verifies an acceptable new name. Fixed durations and **Until lifted** work independently of name changes. Automatic unblocking requires Live. Existing manual blocks and blocks changed by another moderator stay separate. Change a member’s posting access manually under **Members**.

Choose **Review → View profile** to check the person. **Allow this name** applies to that membership and spelling in this group. Revoke it under **Name protection → Allowed names**. **Dismiss** closes just this review.

## Inbox and Members

- **Inbox** collects flagged posts and member reports. Reports target the quoted post. **Keep** closes a case locally. For linked reports, choose the archive audience or close just the review. Reopen it from **Activity**. Manual removal requires Live and confirmation.
- **Members** opens a searchable list. You can also click an author in the inbox. **Warn in group** sends a public mention. **Add strike** is a private record you can undo. Strikes never trigger a ban automatically.
- **Member history** shows recent actions and reviews. **Private notes** stay in Vena and are visible to paired devices. **Trust this member** skips only the selected rules for this membership. Reports are always checked. You can forgive a warning, undo the last strike, reset escalation or lift a Vena ban in Live. Removing a member or a post cannot be undone.
- **Ban posts** hides posts from the group for 5 minutes, 1 hour, 1 day, 7 days or until lifted. The person stays in the group. Vena uses [SimpleX group blocking](https://simplex.chat/docs/guide/secret-groups.html#blocking-members). It does not prevent rejoining.
- Timers survive a restart. **Unblock due** means Live must be running and connected to lift the ban. Vena retries overdue lifts and leaves blocks set by other moderators alone.
- For automatic and Inbox removal, Vena checks roles and recent originals (up to 200 items). Messages checks selected posts individually. Automatic rules and Inbox removals skip privileged authors, private conversations, support threads, business chats and channels. Check SimpleX before retrying any unconfirmed action.

## Local data

Protect the entire [profile folder](install.md#keep-your-profile). It contains Vena’s SimpleX identity, keys, contacts and chat databases alongside the inbox. Back it up while Vena is stopped. Deleting it loses the bot identity. No custom database passphrase is configured. Use a trusted computer with access controls.

Vena keeps inbox entries for seven days after their last change and member activity for seven days. Activity shows up to 300 recent member actions. Join times expire after 30 days. Rules, saved commands, notes, name and trust exceptions and ban timers persist. Vena retains a fingerprint of each current name conflict to avoid repeated actions. Warning and strike counts persist until forgiven or expired. SimpleX manages its own chat databases separately.

Links in flagged messages are displayed as text. The server checks the host, origin and session token for changes. Other software or users on this computer can still reach the local interface. Keep that port on loopback. Use [device pairing](install.md#use-another-device) for access over HTTPS. Paired devices can read the same private notes and reviews.

If you used Scout, keep the original database filenames when moving your profile. Vena uses the same profile and records. Reconnecting preserves the saved SimpleX name and picture.
