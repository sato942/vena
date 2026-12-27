# SimpleX SDK coverage

[Personal client](../client/live/README.md) · [Guard](guide.md) · [Product direction](proposals/README.md)

Use the generated API in the [pinned Python SDK](../requirements.txt) as a reproducible contract. Version 7.1.3 declares 75 commands, 73 response tags and 54 event tags. [Vena Personal](../client/live/bridge.hpp) calls the native 7.1.7.0 core. Guard uses the Python package. Check both before relying on a wire format.

The table describes **standalone Personal**. A Guard command, a Desktop-only feature or the presence of a core library never establishes a working Personal flow. “Available” covers the described path. “Partial” identifies missing behavior. “Open” means there is no corresponding flow yet. Tests cover subsets. Use `python -B tools/sdk_inventory.py` to compare this table to the installed SDK. This checks the inventory only.

| Surface | State | Commands | Reachable behavior or gap |
| --- | --- | --- | --- |
| Session | Available | `ShowActiveUser` `StartChat` `APIStopChat` | Open, start and stop the personal controller. |
| Profile creation | Partial | `CreateActiveUser` `ListUsers` | Create and list visible personal profiles. Relay and service identities, generated names and past timestamps remain outside the chooser. |
| Identity | Partial | `APISetActiveUser` `APIDeleteUser` | Switch visible profiles and delete an inactive one with optional queue removal. No password-based hidden-profile flow. |
| Profile | Partial | `APIUpdateProfile` | Display name, full name, short bio, [multiline description](../client/live/README.md#descriptions) and [picture](../client/live/README.md#pictures). Badged profiles still require SimpleX for edits. |
| Personal address | Available | `APICreateMyAddress` `APIDeleteMyAddress` `APIShowMyAddress` `APISetProfileAddress` | Create, inspect, copy, show, hide and delete the active user's address. |
| Address options | Partial | `APISetUserDomain` `APISetAddressSettings` | Registered name input and ordinary approval settings. No verification with a registered name yet. Business and custom acceptance policies are preserved. |
| Invitations | Partial | `APIAddContact` `Connect` | Normal and Incognito invitations. Check pasted links before connecting. Named targets and the full-link fallback still need coverage. |
| Connection plans | Partial | `APIConnectPlan` `APIConnect` `APIPrepareContact` `APIPrepareGroup` `APIConnectPreparedContact` `APIConnectPreparedGroup` `APIConnectContactViaAddress` | Review before connecting, choose Incognito, open known chats and send an optional first message when supported. No explicit resolver modes, alternate name selection, owner contact selection or prepared-chat recovery. The existing-contact address path needs a relay test. |
| Requests | Available | `APIAcceptContact` `APIRejectContact` | Accept or decline a direct request. Decline requires confirmation. |
| Request defaults | Available | `APISetUserAutoAcceptMemberContacts` `APISetUserAutoAcceptGroupInvitations` | Configure per-profile acceptance. Read back the saved profile after both changes. |
| Conversations | Partial | `APIGetChats` `APIGetChat` `APIChatItemsRead` | Direct chats and main group threads, [first unread positioning and visible-item reads](../client/live/RESULTS.md#unread-messages), bidirectional paging and local text search with jumps to results. Other chat types and filters remain. |
| Directories | Available | `APIListContacts` `APIListGroups` | Search contacts, groups and groups in common. Name search is local. Disconnected results without a chat cannot start a connection here. |
| Conversation details | Partial | `APIContactInfo` `APISetContactPrefs` | Show profile, Incognito identity and queue counts. Edit seven per-contact feature permissions and the timer. [Advertised commands](../client/live/README.md#slash-commands) are available in the composer. Detailed queue states remain. |
| Conversation removal | Partial | `APIDeleteChat` | Clear direct history, disconnect with or without history, erase inactive history and end an owned group. Pending connections and scoped chats are missing. |
| Message details | Available | `APIGetChatItemInfo` | Browse versions and timestamps. Refresh [delivery by member](../client/live/RESULTS.md#message-delivery-and-sources), local read status, file hosts and available forwarding context. Forwarding examples used generated data. |
| Messages | Partial | `APISendMessages` `APIUpdateChatItem` `APIDeleteChatItem` `APIChatItemReaction` | Single text messages, files with captions, quotes, edits, [regular group mentions](../client/live/RESULTS.md#group-mentions), [one-message timers](../client/live/RESULTS.md#message-timers), single and bulk local and broadcast deletion and six reaction choices. Missing other content, bulk sends, other deletion modes, signing, live messages and arbitrary timers. |
| Message moderation | Available | `APIDeleteMemberChatItem` | Moderate one or [several eligible posts](../client/live/RESULTS.md#multi-message-actions) as the current user. Recheck membership, content and permissions before submitting. |
| Sharing | Available | `APIShareMyAddress` `APIShareChatMsgContent` | Confirm the destination and send an address or channel card. Received a verified channel card and used it to join. |
| Attachments | Partial | `ReceiveFile` `CancelFile` | Encrypted downloads, explicit export, cancellation and Stop sharing. No inline media or selection of download encryption mode. |
| Groups | Available | `APIListMembers` `APIJoinGroup` `APILeaveGroup` | Join, browse the roster and leave. |
| Group creation | Partial | `APINewGroup` | Create regular and Incognito groups by name. Optional profile fields are configured after creation. |
| Group profile | Partial | `APIUpdateGroupProfile` | Edit names, pictures, short description, [multiline welcome message](../client/live/README.md#descriptions), layout, link review, 13 [group permissions](../client/live/RESULTS.md#group-permissions) and [nested commands](../client/live/RESULTS.md#slash-commands). Webpage and embedding settings for public profiles remain outside the editor. |
| Invitations | Available | `APIAddMember` | Invite a contact with a [supported starting role](../client/live/RESULTS.md#starting-roles-and-removal). Verified Moderator invitation and join. |
| Admission | Partial | `APIAcceptMember` | Owner approval with starting role verified over relays. The Moderator picker has a synthetic test. Live Moderator approval remains unverified. |
| Membership | Available | `APIMembersRole` `APIBlockMembersForAll` `APIRemoveMembers` | Change [supported roles](../client/live/RESULTS.md#starting-roles-and-removal), block, unblock or remove one or several active members. Group-wide message deletion is optional. |
| Member contacts | Partial | `APIAddMemberViaGroup` `APICreateMemberContact` `APISendMemberContactInvitation` | Invite to another group with a starting role, request a chat with optional text, accept an incoming request or reopen a contact. Non-text greetings and recovery testing remain. |
| Group links | Available | `APICreateGroupLink` `APIGroupLinkMemberRole` `APIDeleteGroupLink` `APIGetGroupLink` | Inspect, create, change initial role and revoke. |
| Channels | Available | `APINewPublicGroup` `APIGetGroupRelays` `APIAddGroupRelays` | [Create a channel](../client/live/README.md#channels), choose enabled relays, check delivery status, add relays and copy a public link. |
| Channel names | Partial | `APIVerifyGroupDomain` | Check a claimed name. Owners can set or clear it using a native core extension. A successful check with a registered name needs verification. |
| Relay operators | Open | `APIAllowRelayGroup` | Clear a channel rejection on a relay account. Personal profiles do not operate relays. |
| Chat metadata | Partial | `APISetGroupCustomData` `APISetContactCustomData` | Add, edit or remove a local note in a contact or group. Custom data outside Vena's own note field has no editor. |
| Services | Open | `APISendServiceResponse` | Responses from service identities. |
| Network | Partial | `APIGetNetworkConfig` `APISetNetworkConfig` `APIGetUserServers` | Read configured hosts and operators. Edit message proxy, fallback, web port and session grouping. SOCKS, host policies, timeouts, keepalive, concurrency, ping and logging controls remain. |
| Remote control | Open | `ConnectRemoteCtrl` `VerifyRemoteCtrlSession` | The local Desktop connector uses its own restricted protocol. |

## Verification boundaries

- [Channel and sharing checks](../client/live/RESULTS.md#channels) cover two temporary channel relays, observer delivery, sending and receiving cards and joining from a received card.

- [History paging](../client/live/RESULTS.md#history-paging) covers a 770-post group, text search in both directions, opening a matching direct message and preserving an unsent draft.

- [Member contact checks](../client/live/RESULTS.md#member-contacts) cover two-way direct requests, first-message receipt, an invitation to a second group and policy changes after connecting. Incoming acceptance uses the native core’s separate `/_accept member contact` command.
- [Network checks](../client/live/RESULTS.md#network-settings) verified persistence, rollback and refusal to start with damaged preferences. Server configuration is distinct from confirmed traffic routing.
- [Directories and removal](../client/live/RESULTS.md#chat-details-and-directories) cover the tested permissions, archived chats, group roles and confirmation behavior. Untested variants include peer notification, ending a group with other members and the remaining feature policies.

- [Connection checks](../client/live/RESULTS.md#checking-links) confirmed a prepared invitation with first-message delivery, a prepared group join, known and own links, and Incognito in both directions.

- [Personal file lab](../client/live/RESULTS.md#file-transfers) checks a real round trip with two temporary Windows core profiles, non-overwrite and sender cancellation. The native picker is substituted. [Sharing checks](../client/live/RESULTS.md#sharing) exercise real address delivery and a simulated public group picker.

- [Hosting delivery lab](../hosting/delivery.py) verified two temporary Python SDK profiles on isolated SMP and XFTP servers. The running 7.1.3 core returned `xftp` in `fileProtocol` while the generated type lists `XFTP`. Use completion events and byte comparisons for transfer tests. Server changes required the chat controller to be running. These checks do not establish a Personal attachment workflow.

- [Membership lab](../client/live/lab/people.blood) exercises actual UI dispatch and a standalone native worker against temporary stores. The two-account relay run covers a direct invitation, a group invitation and join, role changes, blocking, unblocking, removal, a group rename and link lifecycle. It does not exercise every role or pending-approval combination.
- The same lab edits profile fields, toggles member contacts and group invitations, creates a personal address, changes its visibility and request policy, and deletes it. On the pinned Windows core, `/user` returned stale acceptance flags after `cmdOk`. The worker checks the current user's record via `/users`. Saved settings and actual incoming request delivery are separate checks.
- The [message checks](../client/live/RESULTS.md#conversation-layout) compare two versions of an edited post and delete its local copy. A mismatched broadcast confirmation was refused. A separate single-member group post and an address card returned successful broadcast deletion responses. The network run adds and removes a thumbs-up, reads back both reaction states and confirms a moderation command. It does not verify erasure on another device.
- [Earlier messaging checks](../client/live/RESULTS.md) and [migration evidence](../client/live/MIGRATION.md) apply to their stated builds. The [shared Desktop connector](../client/desktop/README.md) has its own permission boundary.
- A command match is only the first layer. Verify argument variants, response data, errors, subscription and reconnect behavior, event handling, SDK convenience methods and native file helpers. Personal currently refreshes snapshots for many events. It cannot yet present every event or response. Keep unverified behaviors open.
- [Profile checks](../client/live/RESULTS.md#profiles) include same-name groups, draft and attachment isolation, Guard pairing scope, inactive deletion and relaunch. Initial migration still requires one visible identity.
