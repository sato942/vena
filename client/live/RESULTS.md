# Vena Personal verification

## Profiles

The Windows `--profiles` fixture created independent groups with identical names under two visible users. The client restored the correct draft on both sides and rejected an upload approval issued before switching. A command issued during creation was refused. A stale selection, an active-profile deletion and an incorrect name were refused. Enter did not delete a profile. The lab removed inactive profiles with each queue option, verified that their entries disappeared, created another profile and reopened the store. The last active profile persisted. Drafts did not survive restart. This test does not verify relay-side queue removal.

The `--guard-network` fixture paired a group Admin in Preview, saved a rule, switched to a different profile, created a group of the same name and verified that it required its own pairing. Switching back restored the draft and the authorized room session. The test explicitly disconnected that session afterward. The [migration test](MIGRATION.md) also reopened a transferred database after adding a profile.

The native 7.1.7.0 core returned `agentUserId` as a decimal string. The generated SDK describes an integer. Vena validates either representation. A separate disposable core check confirmed that `/users` includes hidden entries. The picker excludes those entries and service identities. There is no hidden-profile sign-in flow.

## Slash commands

In `--people`, a disposable owner added `/rules` and a submenu with `/faq`, renamed and reordered the submenu, changed the argument hint and removed a temporary command. The editor refused a stale ticket and a two-word keyword. Enter on the deletion prompt left the submenu intact. Cancel restored the unsaved name, and closing the editor restored the chat draft. The role check in the view used a simulated lower permission. The worker loads the current owner and menu before each change.

After the group permission tests, `--people-network` checked the menu from the second account’s own group record. It received the expected order, submenu name and `/faq <question>` hint. The owner then renamed the submenu while the member was connected. The second account read back the new name and the unchanged nested command from its own store.

The `--people-network` fixture received `/schedule` in the profile of a second disposable account. Completing `/sch` inserted the full text and left the send queue idle. A separate native check created a group with a command and a submenu. Both the sparse profile and the full group preferences retained the labels, keywords and parameter hint.

The picker test used a generated group snapshot. It checked the command count separately from posts, keyboard and pointer navigation, nested labels, an Arabic keyword, argument hints, dismissal, draft protection and removal of suggestions on the next empty menu. It also rejected two malformed entries containing line breaks. The picker reads up to 256 entries, including menus, through six levels of nesting. It inserts plain text for review even when the command needs no argument. These checks did not invoke a bot.

The offscreen captures show the suggestion list. Windows did not render the hidden single-line child control into those frames. The fixture reads the query and inserted text directly from the edit control. Visible-window rendering of that field remains unverified.

## Profile and group pictures

The Windows `--people` fixture staged a local PNG using the repository icon. It checked that Enter did not publish a preview, backing out invalidated the save ticket, saving preserved other fields and removal cleared the stored picture. Both personal and owner flows read the profile back from the core. The test picker supplies a local file instead of operating the Windows chooser. The `--profiles` runs checked different profiles, restored the correct picture after switching back and found it again after restart.

With `--people-network` the second disposable account read the expected picture bytes from both the contact and the renamed group. Its own JPEG appeared on the first account's member and message rows. The Windows 7.1.7.0 and 7.1.3.0 cores accepted a profile or group update with `data:image/jpeg` but returned an empty picture. Both kept `data:image/jpg`. Guard now converts between browser JPEG and SimpleX JPG. Its separate local exercise saved, read back and removed a JPEG in an empty disposable group.

On the same PC the 5,000-group `--list-bench` measured 0.6886 ms median and 0.7670 ms p95 for scrolling with initials. With a repeated, already decoded 128 × 128 picture it measured 0.7107 ms and 0.8184 ms. Both partial draws matched full RGB frames. This measures 60 warm offscreen draws per case. It excludes cold decoding and does not represent 5,000 different photographs. The lab also checked the compressed source limit with 5,000 distinct strings and the 96-tile limit with 128 uploads.

The worker accepts local files up to 16 MiB and 50 megapixels. Received thumbnails are limited to 25,000 encoded bytes and 4 megapixels. The list has a 12 MiB encoded budget with another 4 MiB reserved for opened views and previews. The 96 decoded tiles hold up to 6 MiB of pixel data before graphics overhead. Unavailable images fall back to initials or the group icon. Shared and Desktop views retain their existing text-only profile protocol.

## Member contacts

The `--members-network` lab joined a group through a link, starting without a direct connection. Both scenarios used fresh Windows 7.1.7.0 stores and real relays.

- Outgoing. An ordinary member invited the group owner to a second group they owned. The peer saw a pending invitation to that group. The sender then requested a direct chat. The peer accepted, verified the first message and connected.
- Incoming. A separate peer requested a chat. The native client showed the sender, group and message before accepting. Both controllers reported a usable connection.
- In each case the group owner then disabled new direct messages. The existing chat still opened from Members and the group draft survived. The worker refused a cross-group invitation request dispatched after the control disappeared. A separate core check rejected new contact creation under the default disabled policy.

The narrow light run also substituted an expired destination choice and verified refusal. The flows passed at 1380 × 894 and 420 × 820, then again with reduced windows including 345 × 490. The checks use synthetic input and offscreen rendering. The screenshots omit text in native edit controls.

The receiving profile saw the selected Observer role in the pending invitation. Acceptance of the second group invitation, Incognito, automatic acceptance, recovery from an interrupted send and every combination of roles have not been verified here.

## Group profiles

The Windows `--people` fixture created a regular group, set its full name, short description, Unicode welcome message and suggested layout, then cleared the welcome message and layout. It checked the saved fields after each change, refused a stale rename and saved a fresh name. The group draft survived. In a second group it enabled Incognito, checked the different identity in Chat details and confirmed that only the link option appeared under Invite. This test used a new empty group and did not test joining that Incognito group from another device. A separate native check compared creator profile IDs on both types of group.

### Descriptions

The Windows `--people` fixture saved and reopened a multiline **About me**, preserved it during picture edits and cleared it without changing the short bio. It dispatched Enter and Ctrl+Enter through the native edit control, kept blank lines and Arabic, saved and reopened exactly 8,000 UTF-8 bytes and blocked an 18,000-byte value before submission. An owner set and cleared a multiline group welcome message. **Read more** showed the short description and welcome message together in a read-only control. Closing it restored the draft.

These checks passed in disposable stores at 1380 × 894, 850 × 630, 420 × 820 and 345 × 490. The fixture renders the multiline control into the offscreen frame. The separate `--people-network` run verified the exact personal description on the second account after connecting. The group welcome message was cleared before that account joined.

## Group permissions

The Windows `--people` lab opened the owner's permission editor, changed each of the 14 settings and restored the original effective choices. It checked the saved values, the group name and descriptions and the unsent draft. It rejected zero and oversized durations, cleared both optional time limits and refused an expired ticket. Enter never submitted a change. The lab used the 7.1.7.0 core and a new group. A saved preference does not verify how another client enforces each feature.

The `--admission-network` lab enabled owner review, created a Member link and connected a second disposable profile through real relays. The owner opened the pending request, selected Observer and approved it. The other controller independently reported an active Observer membership. Moderator approval, declined requests and simultaneous edits from another owner were not exercised on relays.

## Starting roles and removal

The synthetic Moderator case exercised nine selectable members across three pages, excluded a pending request, rejected mixed block states and paged through the review. It did not send a command. This and the expired Leave confirmation check passed at 1380 × 894, 850 × 630, 420 × 820 and 345 × 490. An unchanged roster refresh preserves an open multi-selection. Single-member confirmations expire on refresh.

The `--bulk-network` lab used three disposable profiles on real relays at 1380 × 894 in dark mode and 420 × 820 in light mode. The owner selected members across two name searches. A duplicated selection was rejected. One role command made both members Observers. Each member’s own core then reported the new role. Combining one current selection with one expired selection left both unblocked.

The owner blocked both members, unblocked them and removed them with message deletion selected. The lab checked the complete set of affected IDs, the response flags and the owner’s refreshed member list after each action. It preserved a draft and tested cancelling an ownership change. It did not grant ownership, inspect the other devices for deleted content or establish atomicity if the core fails partway through an action. Vena never automatically retries an unconfirmed result.

The Windows `--people-network` lab refused a blank ownership confirmation, invited a contact as Moderator and checked the joined roster. It changed that member to Observer, blocked and unblocked them, then removed them with message deletion enabled. The core returned the chosen deletion flag and the member disappeared from the roster. This does not establish erasure on another device. The moderator approval picker used a synthetic request, with no live approval.

The SDK's role type includes Author and Relay. On the bundled 7.1.7.0 core, a command parsing check with chat stopped returned `commandError` for those roles in direct and cross-group invites, approvals, role changes and group link creation. The other five roles reached `chatNotStarted`. The picker restricts link creation to Observer and Member and omits unsupported assignments.

## Network settings

The standalone 7.1.7.0 core accepted `/_network` and returned the changed option from `/network`. Reopening that disposable store in a new controller lost the change. Vena now saves four choices and applies them before `/_start`.

The Windows `--people` lab read the three server categories, checked hostname filtering, changed message proxy and fallback, rejected an expired confirmation and restored defaults. Holding the preferences file open prevented replacement. The lab verified that the previous session mode was restored after that failure. Separate launches verified a saved web port choice, restored defaults and refused startup with a damaged preferences file. `--people-network` verified ordinary messaging between two disposable profiles after restoring defaults.

These checks verify configuration and readback. They do not measure which relay handled a particular message, validate a SOCKS setup, establish the reachability of the listed servers or test changes on a personal profile.

## Chat details and directories

The `--people` and `--people-network` fixtures added, reopened, edited and removed a private note in a disposable group and direct chat. The check included Arabic text, keeping a draft, refusing a stale save and requiring a button press to remove the note. The small layout was also checked at 345 × 490. The core accepted `/_set custom` for each chat type. The worker uses the key `app.vena.personal.note`.

The core replaces the entire custom data object. A separate in-process merge check round-tripped a foreign object containing a nested list, a long integer and a high-precision decimal through adding, editing and removing the Vena key. The direct and group notes were tested with initially empty custom data. External writers and migration of these notes were not exercised.

The standalone 7.1.7.0 lab used fresh stores. `--people` verified search, draft preservation, refusing a direct-chat clear request for a group, removing local history after leaving and ending an empty owner-created group. Lowercase confirmation and Enter did not end the group. The group screens were also inspected at 345 × 490 in light mode.

`--people-network` connected two disposable profiles over real relays. A direct contact showed the expected identity, send and receive queues and a shared group. The test disabled reactions, set a 600-second timer, checked both saved settings, restored defaults and rejected an expired deletion confirmation. It confirmed the separate Incognito identity and deleted that connection and chat. The original contact was still usable after clearing. Disconnecting kept a subsequent message read-only, then local deletion succeeded. Notification stayed off. Ending a group with other members, notification delivery and other individual permissions were not tested.

The `--list-bench` fixture alternated two queries over 5,000 fictional chats. Each returned 1,111 matches. Reading the new input, filtering and drawing an offscreen frame took 1.0963 ms median and 1.2395 ms p95 across 60 samples after warmup. The fixture navigated to the final match and filtered back to one. This excludes fetching directories, hardware input and display latency.

## Checking links

The Windows `--people-network` run checked a one-time invitation from a temporary peer, ignored Enter on the confirmation screen and connected after an explicit click. The peer received the first message. Checking the same link again identified the existing contact. Opening a card for the user's own address produced an own-link result with no connect action.

A second invitation was accepted with Incognito enabled. The peer's connection event showed a different display name from the active profile. The `--files-network` run exercised the other direction by creating an Incognito invitation and checking the peer's view before the file round trip. The `--guard-network` run checked the expected group name, availability of the join-message field, a prepared group join and subsequent role assignment. These runs used only disposable identities on real relays.

Remaining checks include connecting to an existing contact via an address, business addresses, relay-backed groups, other users' signed cards, recovery from interrupted prepared connections and link resolution variants.

## Conversation layout

The standalone message menu was checked in wide dark and narrow light windows, including 345 × 490. The fixture right-clicked a grouped post, chose Copy text, preserved a draft, used the keyboard dispatch to reply and checked that a shifted row kept its target. A changed post closed the menu. Copy verified the expected UTF-8 text without touching the Windows clipboard. Physical keyboard input and clipboard history were not tested.

In a disposable group, Enter left the delete confirmation open. The worker rejected a mismatched preview, then the lab edited a post and inspected both versions before removing the local copy. A separate post containing a non-ASCII character was deleted in a group with no peers. The two-profile relay run added a thumbs-up in Message details and removed it from the menu. Both states were read back from the core.

The recipient also confirmed receipt of an address card. Its sender's menu offered no Copy text action, kept the link out of the confirmation and obtained a successful deletion response from the core. Removal on the recipient's device was not checked.

With the menu changes, `--scroll-bench` measured 0.8658 ms median and 1.0285 ms p95 for 700 items under the [offscreen workload](#scrolling-through-older-messages). This measures scrolling with the menu closed.

The `--people` fixture renders ten fictional messages through the native projection and Blood view before opening a temporary store. The checks cover local date changes, separate headers for two members with the same name, a three-message run, and replying to its middle message using the hover bar. Layouts were inspected in both themes at widths from 345 to 1380 pixels. The relay test also found a sent card by its profile name.

Only adjacent plain posts from the same sender less than five minutes apart share a header. A run has at most six posts. Group messages require matching member IDs. The restricted Desktop view omits incoming member IDs and keeps those posts separate. The timing comparison below predates message grouping.

## Message delivery and sources

**Message details → Delivery** reads an item snapshot from the standalone core. **Refresh** asks again about the same chat and message. A receipt represents delivery. The only read state shown is local. Names come from a fresh group roster, so unavailable names appear as **Unknown member**. Opening the delivery page hides reaction and removal actions.

With two disposable profiles, `--people-network` checked **Read here** for an incoming group post, then sent a different post to the group. The second core received the expected text in that group. Refresh showed **Sent** and the member name with **Sent · No proxy** on the sender. This run did not produce a **Received** receipt in the snapshot. No inference about reading or network routing is made from this test.

The `--people` fixture supplied mixed delivery states, a forwarded contact message and two file server strings. The UI displayed the source name and matched the original chat and item IDs before showing the local time. Only a valid hostname appeared. A missing roster name and a mismatched receipt had distinct labels. The fixture checked paging by button and arrows, and returning to an earlier edit after refreshing. These cases used generated data. Actual forwarded messages, receipt mismatches and server lists in this view still need end-to-end checks.

## Sharing

The Windows `--people-network` run delivered a personal address card over real relays. A second disposable 7.1.7.0 controller recognized the contact card and expected profile. The sender ignored Enter at confirmation, rejected an expired review, preserved a draft and reopened the sent card without connecting. The personal address was absent during the separate missing-address check.

The picker, filtering and link to address settings were exercised in both themes down to 345 × 490. The core refused a request for a private group card. The offline picker uses a fictional public group. See the [channel test](#channels) for actual card delivery and joining.

One repeat failed at the joiner's first group send before the card test. The harness now checks the joiner's own membership before sending once. The next full run passed. The earlier failure did not capture a specific engine error.

## Channels

The Windows `--channels-network` lab runs the standalone 7.1.7.0 core. Each case generates two temporary channel relay profiles, a Personal owner, a subscriber and a contact. Only those two channel relays can be selected. SimpleX message transport uses the network.

Regular and Incognito owners each created **Studio** with one relay and added a second relay. Both became active. The UI rejected an empty choice and an expired selection before creation. Enter at review did nothing. The lab intercepted **Copy channel link** in memory. The subscriber joined through that link as an Observer and received the owner's **Studio bulletin** post.

The contact received **Studio** as a card in a direct message and sent back a separate channel, **Gallery**. Vena opened the received card, displayed the core's verification result, joined as an Observer, withheld owner controls and received **Gallery news**. Screens were inspected at 345 × 490 in light mode and 1380 × 894 in dark mode.

The name test checked a missing claim and rejected malformed input locally. No registered domain, public directory listing, live domain proof, physical clipboard or operator-side rejection reset was tested. The lab uses neither the personal store nor Guard.

## File transfers

On Windows x64, the `--files-network` lab connected two fresh 7.1.7.0 profiles over real relays. Personal sent a 384 KiB random file with a caption. The peer downloaded and sent the same bytes back. The original, peer download and exported copy matched byte for byte. The two managed copies differed from the original. A second export to the same name was refused. Confirming **Stop sharing** changed the sender's completed XFTP upload to **Cancelled**. Server deletion was not independently checked.

The lab supplies file paths in place of the Windows picker. It checks dispatch, review and cancellation controls. The system picker, interrupted downloads, group transfers and migrated attachments remain unverified. On this core, cancelling an unopened XFTP offer left the offer available. Vena omits a permanent decline action.

## Hosting in Settings

The Windows `--people` lab tested **Restore** at 1380 × 894, 850 × 630, 420 × 820 and 345 × 490. Back preserved the setup hostname. The UI rejected an invalid code and showed the recovered host, build, file count and quota for the accepted code. Enter did not apply the plan. The fixture reported a prepared Files service with **Start** as a separate action. The installed Guard service did not offer restoration. These checks used simulated operator replies. See the [Linux operator tests](../../hosting/README.md#verification) for actual storage and delivery.

The recovery fixture displayed a stopped Files replacement, hid backup controls and showed the reminder to keep the original offline. Enter did not activate the service. The Windows fixture used simulated responses at 345 × 490 and 850 × 630. The [Debian cutover](../../hosting/README.md#verification) tested full activation independently.

The native Windows lab displayed a simulated port mismatch, refused restart while the service was unavailable, refreshed the check and kept Guard visible. A healthy service showed the network binding and Docker restart count. The Linux [service checks](../../hosting/README.md#verification) used real disposable containers separately.

The Windows fixture reviewed a different Guard source build, ignored Enter, selected the prepared container and showed a warning about incompatible storage before Start. It cancelled Start and selected the previous build through a separate rollback review. The fixture uses synthetic responses. See the [Linux exercise](../../hosting/README.md#verification) for container behavior.

The Windows fixture shows the operator login and recipient fingerprint for a stopped service. Enter performed no backup. An explicit click with a simulated successful response showed the UTC backup time and left the service stopped. The Linux operator was tested separately in the [offline recovery drill](../../hosting/README.md#recover-offline).

The disposable `--people` flow uses fixture responses with networking and clipboard export disabled for Hosting. It checks invalid logins, a status response, a Files plan, cancelling back to the entered domain, ignoring Enter at confirmation and refusing a changed plan. Desktop dark and compact light layouts were inspected down to 345 × 490.

A separate Windows run used the native SSH worker with test-only identity, port and known-hosts options. A loopback SSH endpoint accepted the temporary key and routed only status and a local SMP installation plan to the Linux operator. Both returned to the Blood UI. The [Docker exercise](../../hosting/README.md#verification) checked actual changes separately. Applying changes through a remote SSH server, public reachability and clipboard export remain unverified.

## Guard room inbox

The `--guard-network` lab tested custom numbers over loopback in a temporary group on real relays. Personal rejected a fractional wait and a number above 43,200 minutes. The Admin reviewed seven minutes, went back and saved 17 minutes in Preview. Enter did not save from the review screen. Re-entering 17 offered no further update. Guard’s store showed one new revision, no change in the other group and no Live session.

The disposable HTTP tests in `test_room_access.py` cover both ends of all 15 numeric ranges, invalid types, permission changes, replaced offers, stale revisions and a replaced Live session. They exercise the save path in Live with a synthetic roster. The relay test kept the custom limit in Preview.

The Windows `--guard-actions-network` lab paired an Admin with both rule and member access and joined a second disposable Personal profile as an ordinary member. In Preview the picker excluded staff and the record exposed no actions. The harness then enabled Live in that temporary group only. The Admin window received Guard's public warning on the real group thread. The test recorded a strike, applied a five-minute posting block, read back the block and lifted it. Guard's activity contained exactly those four member actions. The final roster showed the member unblocked. The room session was disconnected and Live was disabled. The test did not wait for automatic expiry.

Before disabling Live, the owner changed reporting, admin support, session and file roles, comment duration, disappearing messages and signing through Guard. The 7.1.3.0 SDK core returned the new settings after each save and the original effective choices after restoration. This checks the owner's group state. Other devices' enforcement of each feature remains unverified.

The workflow passed at 420 × 820 and 345 × 490 in offscreen Windows fixtures. Pairing and revocation with member access passed in headless Edge at 320, 370 and 1280 pixels using a temporary loopback server and simulated roster. Unit tests cover replay, Preview, session replacement, member changes, direct attempts to target staff, counter changes and external blocks.

The extended Windows lab first verified that a paired Moderator could review a post without rule access. After disconnection, the fixture promoted that test member to Admin and issued a separate rule-editing code. In Preview the native panel changed **All links** from **Off** to **Warn**, enabled escalation, selected **Per rule**, opted links into counting, selected **Custom** and set the second penalty to a one-day block. The lab read back all six changes. The group default remained a one-hour block. The other group stayed at revision zero. The session ended on disconnect.

Loopback tests with simulated membership cover a role downgrade, concurrent revision, replaced confirmation, Live session change, a confirmed Live save, preserving custom steps through Shared mode, returning to defaults and refusing member removal without Admin. The native escalation test kept Preview enabled throughout.

The Windows `--guard-network` lab connected two disposable profiles using real SimpleX relays, with core 7.1.7.0 in Personal and 7.1.3.0 in Guard. Personal refused a grant for a different group, retrieved the correct group's synthetic review over loopback, kept the post in Preview and restored the local draft after disconnecting. Both themes were checked at 420 pixels. Guard's web pairing controls were checked in Edge at 320, 370 and 1280 pixels.

`test_room_access.py` also covers a temporary HTTPS server with a Python client, role changes, expiry, restricted routes, pagination and stale confirmations. Live removal uses a mocked moderator in that test. Remote Windows pairing and a real Live removal through the room inbox remain unverified.

## Unread messages

The Windows `--unread-network` check sent one batch of 76 direct messages between two disposable profiles on real relays. Personal opened at the first message, kept later messages offscreen unread, updated the badge and reopened at the next unread message. **Jump to latest** reached message 76. The test passed at 1380 × 894 in dark mode and 345 × 490 in light mode. The compact run used the single-chat badge refresh. The test simulated foreground and background focus in the hidden window. Background focus and an open search dialog left all 71 loaded unread rows untouched. The `--people-network` check also read an incoming group message and checked that its badge cleared. These are local read-state checks. Sender-side receipts, operating system focus transitions and every non-message event are unverified.

The `--read-bench` lab measured an isolated badge refresh on the 7.1.7.0 core with empty single-member groups. Each pair alternated order for 24 samples after one warmup per request. Times include native query and Python JSON decoding in milliseconds. They exclude painting, the read command itself and delivery.

| Groups | Full list median | One chat median | Full list p95 | One chat p95 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.016 | 0.658 | 1.301 | 0.740 |
| 30 | 7.960 | 0.759 | 13.502 | 0.953 |
| 120 | 47.264 | 0.903 | 51.215 | 1.080 |

The worker requests `initial=1` for the updated count after a read. If that response lacks usable stats, it refreshes the full list. Real profile sizes, machine load and chat contents affect these timings.

## History paging

The Windows `--history` fixture sent 770 posts in a temporary, single-member group using core 7.1.7.0. The standalone client loaded the latest 70, reached the first post, returned to the newest post by moving forward, jumped to the end and sent the preserved draft from an older page. At each backward step the fixture checked the original row ID and its vertical position in pixels. Each loaded page contained at most 141 items. Both dark and light runs passed, including an extra run with a 345 × 490 light window.

The worker uses `initial` on opening and `around` with one extra item on each end to detect more history. Events without a visible message still count toward the page. The foreground view submits visible incoming items for reading, including on older pages. This fixture did not test expiring posts or a second device. Shared Desktop still uses its approved bounded requests and handles its own read state.

The extended `--history` run compared the 70 loaded matches with 30 results per full-chat search page, paged both ways, checked an empty result and opened post 40 after searching with different capitalization. The selected ID and draft survived the jump. The `--people-network` run found and reopened the first direct greeting between two temporary profiles. A separate native command check showed that the core treats `%` and `_` as wildcards. The immediate on-screen filter uses literal text and folds ASCII case. Whole-chat search follows the core’s text matching and does not promise filename or card title matching.

The existing 1380 × 894 offscreen wheel test measured p95 of 1.4961 ms at 70 rows and 1.5093 ms at 700 synthetic rows after this change. The latter exercises a larger list than the standalone client now keeps. These timings exclude the core’s page fetch and presentation.

## Scrolling through older messages

Windows x64, Blood 0.0.23 release, 1380 × 894 offscreen. The same synthetic conversations were rendered with `0bb38ce` and with cumulative row heights plus binary search. Each run measured 100 wheel events after one warm-up near the oldest loaded post. The timings include input dispatch, Blood layout and Direct2D drawing. They exclude initial history load, core work, visible presentation and screen refresh.

| Messages | Median before | Median after | 95th percentile before | 95th percentile after |
| ---: | ---: | ---: | ---: | ---: |
| 70 | 0.9050 ms | 0.7726 ms | 1.0087 ms | 0.9828 ms |
| 350 | 3.8555 ms | 0.7944 ms | 4.3355 ms | 0.9869 ms |
| 700 | 13.7844 ms | 0.7746 ms | 14.7178 ms | 0.8585 ms |

All 15 offscreen PNGs matched byte for byte between builds, at five scroll positions for each history size. The comparison was a one-time check. To repeat the timing workload on the current source, run `python -B lab/move.py PATH_TO_CORE PATH_TO_YYJSON PATH_TO_MINIZ --scroll-bench` from `client/live`. It opens no store. It also checks the visible row and pixel offset after a rolling update, cached heights against fresh measurements and reflow at another width.

## Chat list refresh

### Member search

The Windows `--list-bench` lab used 5,000 synthetic group members at 1380 × 894. The baseline used `f89a299` with the same timed loops. Each run dropped the first sample and measured 60 warm iterations. The first row alternates up and down near the end of the 111 matches for `Lab 49`. The second measures only the filter change to `Lab 493` in **Members → Select**, leaving 11 matches.

| Workload | Earlier median | New median | Earlier p95 | New p95 |
| --- | ---: | ---: | ---: | ---: |
| Navigate and redraw results | 1.3934 ms | 0.3315 ms | 1.5214 ms | 0.4835 ms |
| Extend a multi-select query | 0.0216 ms | 0.0011 ms | 0.0220 ms | 0.0015 ms |

These offscreen measurements exclude device input, display presentation and network time. They measure these pickers only. Other workloads varied between runs. The optimized member search and multi-select frames each matched a forced full redraw in every RGB pixel. One check opened the expected name deep in the results. The `--people` fixture extended and shortened a query, then replaced the synthetic roster with a fresh core response. The old results disappeared and Enter did not open a stale row.

### Quick switcher

**Ctrl K → Recent** shows unread counts, drafts and group roles. Type `@` or `#` to narrow the list before entering a name. Extending a query searches the previous matches. Replacing text, deleting characters or receiving a fresh list rebuilds the results. The first frame paints the backdrop. Further edits redraw the inside of the dialog until a resize, theme change, tab switch or data update calls for a full frame.

The Windows `--people` fixture checked both prefixes, switching categories, backspacing and returning to a plain search. It compared the dialog redraw to a full frame over mixed chats. The RGB pixels matched at 1380 × 894 and 850 × 630 in dark mode and 420 × 820 and 345 × 490 in light mode. The check covers the offscreen surface. Windows paints the native text field separately.

On this PC, `--list-bench` took 60 samples per workload after warmup at 1380 × 894 with 5,000 groups. Both builds used the same measurement code. Alternating `Lab 4` and `lab 2` returned 1,111 results each time. Extending `lab 49` to `lab 493` narrowed 111 results to 11.

| Workload | Earlier median | New median | Earlier p95 | New p95 |
| --- | ---: | ---: | ---: | ---: |
| Replace query and draw | 1.3759 ms | 0.4645 ms | 1.8357 ms | 0.6338 ms |
| Extend query, filtering only | 0.0239 ms | 0.0012 ms | 0.0249 ms | 0.0015 ms |
| Apply 5,000 chats | 1.0982 ms | 1.1125 ms | 1.2097 ms | 1.3390 ms |
| Sidebar scroll | 0.8237 ms | 0.7306 ms | 1.1193 ms | 0.9354 ms |

The search redraw also matched a full frame in this run. Applying an entire list took slightly longer. Timings exclude display presentation, network activity and the messaging core.

### Group shortcuts and scrolling

The Windows `--people` fixture supplies a mixed list of groups and direct chats, checks the category filters, hover and selection, checks group navigation at both ends and compares a sidebar redraw with a full redraw over a conversation. The offscreen RGB pixels matched. The compact light window was checked down to 345 × 490. The sidebar redraw applies only to wheel navigation on a visible desktop sidebar. The narrow drawer and window resizes use full frames.

The `--list-bench` fixture scrolled near the end of 5,000 groups at 1380 × 894. It measured wheel dispatch through offscreen drawing for 60 samples after warmup. The sidebar redraw also matched the full frame pixel for pixel. The prior UI had no group shortcuts. Both runs used the same workload on this PC.

| Workload | Earlier median | With shortcuts | Earlier p95 | With shortcuts p95 |
| --- | ---: | ---: | ---: | ---: |
| Sidebar scroll | 0.8632 ms | 0.6874 ms | 1.3002 ms | 0.8555 ms |
| Apply 5,000 chats | 1.0152 ms | 1.0332 ms | 1.0828 ms | 1.1568 ms |
| Filter and draw search | 1.1950 ms | 1.2813 ms | 1.4281 ms | 1.6515 ms |

Scrolling improved in this comparison. Snapshot handling and search took slightly longer. Results vary with machine load and exclude display presentation, core work and network traffic. The list keeps one extra index per chat to avoid scanning all earlier rows when scrolling.

### Earlier measurements

Windows x64, Blood 0.0.23 release build. The disposable Windows lab delivers the same rotating snapshots to the live client's list handler, with one warm-up and 60 measured refreshes per size. Each turn checks that the draft, reply and scroll position stay with the same chat. The first run used the linear search in `51ee3df`. The second reused a key-to-row index throughout the session.

| Chats | Median before | Median after | 95th percentile before | 95th percentile after |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 0.0141 ms | 0.0067 ms | 0.0167 ms | 0.0073 ms |
| 1,000 | 1.0251 ms | 0.1555 ms | 1.1163 ms | 0.1940 ms |
| 5,000 | 18.6124 ms | 0.8772 ms | 19.4470 ms | 0.9798 ms |

Run `python -B lab/move.py PATH_TO_CORE PATH_TO_YYJSON PATH_TO_MINIZ --list-bench` from `client/live`. Timings start after a synthetic snapshot has been queued and end when Blood finishes applying it. They exclude engine work, network traffic, JSON decoding and painting. This benchmark opens no chat store. Full typing, rendering and memory targets remain separate measurements.

## 0.2.0 verification

These measurements cover the earlier standalone build. See [the 0.2.1 upgrade and linked-mode tests](LINKED.md) for the newer core. The performance measurements below have not been repeated on 0.2.1.

**27 December 2026** · [Using Vena](README.md) · Windows 11 x64 · Ryzen 9 9950X3D · Blood 0.0.23 · SQLite SimpleX core 7.1.3.0

## What ran

The local release build passed Blood checking and lint. Its 751,616-byte executable uses the separate `core` directory. The installer-free ZIP also includes the source and notices. The release window opened at first-run setup. Windows reported a responsive process and creation of the two stores and protected key file under VenaPersonal. No display name was chosen for the user.

The network checks used a lab compilation of the same controls and worker. Its profile path pointed at a new disposable directory and the window was hidden. A separate test peer ran the same core from a Python test harness. Neither part used a bot identity. No outside participants were involved. Only generated sample conversations and aggregate measurements belong in the verification bundle.

| Check | Observed result |
| --- | --- |
| Invitation and direct messaging | The peer opened a one-time invitation generated in Vena and delivered a message. It received Vena's reply with the original quote and saw the heart reaction. |
| Group invitation | An existing test contact invited Vena to a private group. Vena accepted with the Join button and exchanged posts in both directions. |
| Edits and deletion | The peer saw the edited body and the edit flag. After deletion its history no longer showed that item as an undeleted message. |
| Recovery | An unsent draft survived switching between chats. The app reopened the encrypted store, restored the light theme and both conversations, and received a message sent while closed. |
| Group link and role | A second pair used a short group link. The observer had no Send control. Granting Member access enabled posting without restarting. |
| Layout | The checks exercised desktop, compact and 420-pixel layouts including the narrow chat drawer. The images come from the app's own render target. |
| Isolation | The test controller used unique directories. The production app takes no user-specified database path. The separate offline target still passed its three model tests. |

## Responsiveness

- **3.16 ms** p95 and **7.66 ms** maximum across 208 synthetic character dispatches in the 950 × 894 test. The second peer sent 20 messages in a batch while typing was underway. Vena retained all 208 characters and all 22 expected posts in the group. The measurements cover dispatch through offscreen redraw. Display presentation, physical input and network delivery time are excluded.
- **58.11 MiB median** private memory after the first five seconds and **58.66 MiB peak** in the quiet run. Peak working set was 106.66 MiB. CPU time increased by 0.5312 seconds in 299.91 seconds, or about **0.18% of one core**.
- The quiet check ran in a hidden development build with the engine started on a previously connected test profile. No user interaction was required. It did not prove uninterrupted relay reachability. The final UI and draft refinements were verified separately. The test peer was never a required helper process.
- The archive's `measurements/typing.csv` columns are test phase, elapsed work in ms and completion time in ms from adapter startup. `measurements/idle.csv` records elapsed seconds, private MiB, working set MiB and process CPU seconds. These are small-profile measurements on one high-end machine. The 100,000-post benchmark belongs to the earlier offline prototype.

## Further verification

Use fresh test profiles and consenting participants for further network checks. Repeat on an official mobile client, including a revoked link, delayed approval, role demotion while composing, reconnection on a poor network, disappearing messages, mixed-direction text and sustained delivery on lower-end hardware. Verify real input-to-display latency before making broader speed claims. No public release, compatibility promise or independent security audit is implied.
