# Vena · A community client for SimpleX

**Feasibility proposal** · [One app, optional services](README.md) · [Offline layout example](client-layout.html) · [Blood evaluation](blood.md)

**Responsiveness, speed and a small footprint come first.** A member should be able to open a busy room and start typing immediately, even while SimpleX reconnects. Keep the community layout only if it stays fast on modest hardware.

Open `client-layout.html` locally in a browser. Try **General**, **Announcements** and **Print swap**, then switch communities. The example uses fictional people and keeps changes in memory. It makes no SimpleX connections.

![An offline room with a community switcher, conversation, member list and message box](client-layout.png)

## Performance first

These are proposed targets for the desktop prototype. Measure a release build on a modest four-core laptop with 8 GB of RAM and an SSD. Record the hardware, OS and build with each run. The offline example cannot establish these results.

| What a member notices | Initial target |
| --- | --- |
| Open the app | Within 2 seconds from a cold launch to a usable local inbox, excluding unlock time |
| Type while messages arrive | At least 95% of keystrokes visible within 33 ms |
| Switch to a cached room | At least 95% of switches show the correct recent messages within 50 ms |
| Scroll through history | Smooth 60 Hz scrolling, including while loading older posts. Record missed frames and the longest stall. |
| Leave the app running | Under 150 MiB of private memory across the app and its helpers after settling. Average under 1% of one CPU core over five connected, quiet minutes. |
| Install it | Aim for a download under 50 MiB. Report installed size and any separate runtime downloads too. |

**How to keep it fast**

- Draw recent local conversations first. Connect and catch up in the background. Show a pending message immediately and distinguish it from confirmed delivery.
- Ask the core for one page of history at a time. Keep only a small window of messages on screen, preserve the reader's position and discard stale results after a room switch.
- Process incoming events in small batches. Update the affected row or unread count. Keep search, media decoding, database work and reconnects off the typing path.
- Load thumbnails and member lists on demand. Cap caches, release inactive views and let the app sleep between events. Keep the bot and server tools out of the client process.

**First comparison** — Use the same test profile and transcript for each candidate. Include 100 rooms, 100,000 stored messages, a burst of 20 incoming messages per second and an offline restart. Measure input to displayed frame, cold and warm startup, memory after repeated switches and idle CPU. Time relay delivery separately. Check that no drafts, messages or permission changes are lost under load.

### Offline layout measurement

The example renders up to 50 messages at a time. **Older messages**, **Newer messages** and **Jump to latest** appear only when needed. The table shows median time spent handling a room click and calculating layout.

| Synthetic posts per room | Original layout | Paged layout |
| ---: | ---: | ---: |
| 5 | 0.8 ms | 0.7 ms |
| 1,000 | 35.3 ms | 2.0 ms |
| 10,000 | 349.9 ms | 1.9 ms |

Measured in headless Chrome 159 on Windows x64 at 1200 × 770. Both versions alternated between General and Gear with identical short text posts. Each result uses seven timed switches after two warm-ups, from a scripted click through reading the timeline's layout height. The 10,000-post timeline dropped from 70,003 HTML elements to 351. Both examples held the full synthetic transcript in memory. This test excludes display latency, storage, encryption and networking.

## The experience

Use familiar [Discord navigation](https://support.discord.com/hc/en-us/articles/360045138571-Beginner-s-Guide-to-Discord) with Vena's vermilion V and charcoal palette. Keep the first screen about reading and writing.

- **Left** — Direct messages and community icons. Selecting a community restores the last open room.
- **Beside it** — Rooms arranged by topic. Show unread counts, mute controls and access states only where relevant.
- **Center** — A message timeline with author, time, replies, reactions and a composer. Keep actions nearby on focus, hover or tap.
- **Right** — An optional list of people in the current room. Show actual group roles. Leave it closed on small screens.
- **Phone** — One view at a time, with a clear way back to rooms. Keep the same names, message order and read state.

Use warm light and charcoal dark themes, vermilion accents, visible keyboard focus and text labels for access changes. Avoid blue. Keep hosting controls out of chat and moderation tools out of a regular member's way.

## What a room means

Start with **one private SimpleX group per shared text room**. A community is initially a folder on one device. A category is a heading in that folder. Direct messages remain direct conversations. The same group can be used from the official SimpleX application without installing Vena.

| In the proposed client | In the official SimpleX app | What changes for a member |
| --- | --- | --- |
| Field Notes → General | Field Notes · General | Join this group to participate. |
| Field Notes → Announcements | Field Notes · Announcements | As an Observer, read posts and use permitted reactions. |
| Field Notes → Print swap | A separate invitation | Request access or follow a valid invitation. No messages or roster appear before admission. |
| Direct messages → Noor | A contact chat with Noor | Direct contact requires a valid connection and may require an invitation. |

Naming conventions help people recognize related groups. Use the local profile and chat reference to identify a conversation. Names and avatars can change or be duplicated. A person may use an incognito profile. Never infer that two room members are the same person from their name or photo.

### One invitation for a community

The best way to approach the Discord joining experience is to extend the [welcome page](README.md#a-simpler-invitation). Start with a single **Join General** button. After joining, members can discover optional rooms from a welcome message or a privately shared list.

For a later version, let the desktop client preview that list as a community. Show which groups the user would join, who is inviting them, the profile they will share and which rooms need approval. After confirmation, show each result separately. If two joins succeed and one is pending, open General and keep the pending room visible. Never silently join a room when the organizer updates the list.

Test the format with the official app by offering normal group links alongside the client-specific import. A forwarded page exposes every link on it. Membership restrictions must be enforced by the actual groups, even if the client hides a room.

### Important differences

| Expectation | Practical behavior |
| --- | --- |
| Join once and see every room | Start with a personal folder of existing chats. Later, a shareable list of approved room invitations could let people select several rooms. Track each join independently, including approval, offline invites and failures. Keep staff rooms out of public lists. |
| One member list, custom roles and inherited permissions | [SimpleX roles](https://simplex.chat/docs/guide/secret-groups.html) apply to each group. An admin in General can be an Observer in Announcements. A local label grants no privileges. [Discord-style permission overrides](https://support.discord.com/hc/en-us/articles/206029707-Setting-Up-Permissions-FAQ) would require additional design. |
| Remove or ban someone everywhere | Moderate one group at a time. Cross-room enforcement requires verified identities, authority in every group and a result for each action. Do not promise a universal ban. |
| Access all old posts and search everything | Search locally available history. Respect the group's history preference, deleted or disappearing messages and the selected profile. A new member may see less history. |
| Always know who is online | Show membership and known delivery states only. Do not infer presence from a recent message or invent online indicators. |
| Persistent threads | Start with quoted replies and a local view of related messages. Other clients may show a normal conversation. A reply view is not a separately moderated room. |
| Drop into group voice or share a screen | [SimpleX documents one-to-one calls and no group calls](https://simplex.chat/docs/guide/audio-video-calls.html). Leave voice rooms, streaming and screen sharing outside the first client. An external meeting service would have separate privacy and hosting requirements. |
| Sign in on every device and see the same history | Start with a fresh desktop profile. The official [linked-device flow](https://simplex.chat/docs/guide/linked-devices.html) has its own pairing and local network requirements. Verify compatibility before offering it. |

**Why call them rooms?** SimpleX already has [Channels](https://simplex.chat/docs/guide/channels.html). Their messages are visible to chat relays and lack the end-to-end encryption of private groups. Use ordinary groups for this design. SimpleX Channels remain outside the project scope.

## What we can build on

The [upstream architecture](https://github.com/simplex-chat/simplex-chat/blob/stable/docs/contributing/PROJECT.md) separates the native chat core from the user interface. Use the existing core for protocol handling, storage and encryption. Keep the interface replaceable.

| Path | Best use | Main cost |
| --- | --- | --- |
| Local desktop interface with the existing Python SDK | Fastest way to test rooms, messages and basic interoperability with familiar tools | The [Python package](https://github.com/simplex-chat/simplex-chat/tree/stable/packages/simplex-chat-python) focuses on bots. Check the behavior of a normal user profile and the features it exposes. |
| Desktop interface directly connected to the native core | More control if the Python bindings lack essential operations | More work on native packaging, event handling, version changes and database upgrades. |
| Adapt the official desktop client | Worth comparing if existing mobile profiles, linked devices or calling are essential from day one | Keep a larger fork compatible with upstream changes and maintain a distinct identity. |

**Recommendation** — Use the existing Python SDK to test interoperability. For the desktop build, first measure a thin interface over the native SimpleX core. Compare a native window and a system webview on the same workload before choosing a toolkit. Include every helper process in the comparison. A small HTML file alone tells us little about the memory cost of running it.

[Vena Personal](../../client/live/README.md) has [exchanged real messages](../../client/live/RESULTS.md) using the native core and isolated identities on Windows. The [first prototype](../../client/OFFLINE.md) remains offline. A comparison against an official client in an isolated group remains outstanding. Keep Guard independent throughout.

### Two windows for a single profile

The [7.1.7.0 test](../../client/live/LINKED.md) found two obstacles. Pairing stalled with a Windows profile host. When a Debian host paired, incoming message events went to the linked client alone. Both sides could read the same history on demand.

The [shared engine prototype](../../client/shared/README.md) starts the Desktop UI libraries in a temporary process. Desktop keeps the only profile and event receiver. Vena uses private pipes to submit text and request bounded history when something changes. [Two-window tests](../../client/shared/RESULTS.md) verified live incoming updates, sending from both interfaces, recovery and disconnect. Startup and combined memory remain over target.

The separate [SimpleX and Vena launcher](../../client/desktop/README.md) now opens the installed Desktop 7.1.10 UI with a local connector. Desktop retains control of the active profile, unlock, history and incoming events. An authorized user can open or close the native view with **F8** in Desktop. This remains a private Windows build tied to that version. Keep the temporary test adapter isolated. An upstream interface would reduce the cost of tracking internal Desktop changes.

### Personal client and optional services

Use one Vena window for chat and optional administration. Give personal chat its own storage and identity. Load **Room → Moderation** for authorized rooms and **Settings → Hosting** on demand. Guard and the relays run independently of the window. See [service boundaries](README.md#what-needs-to-stay-independent). Keep Vena Guard's AGPL-3.0-only approach and plan for matching source and third-party notices.

### Evidence from the current installation

Vena Guard [pins](../../requirements.txt) `simplex-chat==7.1.3`. Inspection of the installed `simplex_chat/client.py` and `simplex_chat/types/_commands.py` found the following interfaces. These are candidate building blocks. The offline example does not exercise them.

| Task | Available interface |
| --- | --- |
| Handle a personal profile and events | `Client`, `Profile`, `Client.events()`, `CreateActiveUser` |
| Load conversations and local history | `APIGetChats`, `APIGetChat` with pagination and search, `APIChatItemsRead` |
| Send and interact | `APISendMessages`, `APIUpdateChatItem`, `APIDeleteChatItem`, `APIChatItemReaction` |
| Connect and join | `APIConnectPlan`, `APIConnect`, `APIJoinGroup`, `APIListMembers` |
| Transfer files | `ReceiveFile`, `CancelFile` and composed messages. Verify end-to-end transfer and cancellation separately. |

Guard already [sends messages and reads history](../../desk.py) as a bot. That does not prove personal-client behavior. Keep the bot's database, pairing codes, credentials and admin session out of the client. Store only local organizational preferences alongside the user's profile. Avoid a second permanent copy of message history.

## First working experiment

Use a disposable desktop profile, two ordinary test groups and a consenting tester on the official app. Use the same two groups in both clients.

1. **Identity** — Confirm the test profile appears as an ordinary participant. Join through a link and an invitation. Check an approval delay, a revoked link and a rejected request.
2. **Conversation** — Exchange messages both ways, quote a reply, react, edit and delete. Check how each action appears on the other client. Verify the correct room after switching quickly.
3. **Permissions** — Make the same tester a Member in one room and an Observer in the other. Change roles while connected. Respect the group even when the local display is stale.
4. **Recovery** — Disconnect and reconnect, then restart. Check local history, event ordering, duplicate delivery, unread counts, draft separation and disappearing messages. Confirm pending sends are never silently replayed twice.
5. **Privacy** — Switch profiles and test two people with the same display name. Check that search, cached room lists, notifications and invitations cannot reveal another profile's content.

Run the [performance comparison](#performance-first) on this small working client before adding heavier features. If personal profiles or event recovery fail through Python, test them through the native core before expanding the interface.

**Decision for a first release** — Make a good desktop client for existing SimpleX groups. A shared community directory, synchronized layouts, shared permissions, voice rooms and hosted accounts each need their own feasibility decision. None is required to try the layout.
