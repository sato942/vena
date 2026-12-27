# Vena Personal 0.2.1 · Sharing a Windows profile

**27 December 2026 · Windows 11 x64 · Private evaluation**

**Keep the two profiles separate.** Vena can run alongside SimpleX Desktop with its own identity. The linked experiment could show one profile in two places under test conditions. It could not keep both views current or reliably close the connection. The packaged app has no linking option.

## What changed

Vena now bundles the [SQLite 7.1.7.0 Windows engine](https://github.com/simplex-chat/simplex-chat-libs/releases/tag/core-7.1.7.0), up from 7.1.3.0. A copy of the Windows libraries supplied with SimpleX Desktop 7.1.10 also reported 7.1.7.0. The [build instructions](README.md#build-from-source) identify the dependencies. The upgrade lives in the `core` folder beside `Vena.exe`. Keep them together.

Blood checking, lint and the Windows release build passed. A hidden build with disposable storage exchanged direct messages, quoted a reply, reacted, joined a group, posted, edited and deleted a test message. It restarted successfully. In a separate upgrade test, a profile created on 7.1.3.0 reopened on 7.1.7.0 with direct and group histories, the light theme and a message sent while the app was closed. These checks used synthetic conversations over real relays. [Earlier performance measurements](RESULTS.md) apply to 0.2.0.

No existing SimpleX, Vena or Rook database was opened, copied or moved. The tests used fresh keys, new identities and a private test group. SimpleX Desktop's installed user interface and any real contacts were outside the test.

## Linking results

Here the owner is the engine storing the chat profile. The linked client sends requests to that engine. Both run on the same PC.

| Profile owner | Linked client | Result |
| --- | --- | --- |
| Copy of the Windows Desktop engine | Windows Vena engine | Only the Vena side presented a verification code. Pairing stopped without confirmation. A second Windows-only setup also stalled. The cause is unresolved. |
| Debian under WSL 2, official Linux 7.1.7.0 library | Windows Vena engine | Both verification codes matched. Vena read the active identity, contact, private group and earlier direct and group messages. |
| Fresh Debian test profile | Instrumented native Vena window on Windows | The first attempt timed out during pairing. A second run matched both codes, opened both chats, sent messages and displayed replies. The window did not exit within 22 seconds after the last capture. The test harness cleaned up the session. |

The window used the Blood interface and native worker with test-only pairing and storage changes. Neither the test hooks nor a Linux dependency are part of the Windows app. The preview archive includes two captures of this experiment in `previews/`.

### Did both sides stay current?

The successful engine test used one private peer. For each conversation it sent one incoming message. We observed both event streams for four seconds, then queried each history. We also sent two distinct messages concurrently, one from the owner and one from the linked client.

| Observation while linked | Direct chat | Private group |
| --- | --- | --- |
| Incoming events at the owner | 0 | 0 |
| Incoming events at Vena | 1 | 1 |
| Incoming message after refreshing each history | Once on both sides | Once on both sides |
| Outgoing messages received by the peer | 2 of 2, once each | 2 of 2, once each |
| Outgoing messages in each refreshed history | Both, once each | Both, once each |

After the owner disconnected the link, the next direct message produced one event on the owner and none on Vena. These counts describe a short experiment. They do not establish long-term delivery guarantees.

The [SimpleX linked devices guide](https://simplex.chat/docs/guide/linked-devices.html) describes a desktop controlling a mobile profile. In [Desktop 7.1.10's event routing](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/src/Simplex/Chat/Controller.hs#L1794-L1805), an eligible event goes to the linked client's queue while connected. Only the fallback branch sends an event to the local queue. That matches the result even when pairing succeeded.

## How to repeat safely

1. Start independent core processes with fresh temporary directories and random keys. Check `/v` on each. Create one test peer, connect it privately to the owner, join a private group and confirm a pre-link message in each chat.
2. On the Windows controller, start a fresh remote host on loopback with `/start remote host new addr=127.0.0.1 iface=Loopback`. Pass the invitation privately to the owner's `/crc` command. Compare both complete session codes before confirming with `/verify remote ctrl`. Stop on missing or mismatched codes. Never log codes or invitations.
3. Wait for `remoteHostConnected`. Bind `chat_send_remote_cmd` to the returned remote host ID. Check `/user`, `/_get chats` and `/_get chat` against the test profile before sending. Count `newChatItems` independently on both sides and verify delivery separately on the peer.
4. Stop the link with `/stop remote ctrl` on the owner, check local delivery again, and close each store. Repeat with a new profile for each configuration.

For simultaneous use, the next experiment needs one engine to publish changes to both views, including sends from either side. Prove delivery, revocation, reconnect and clean shutdown with temporary accounts before considering integration with Desktop. Do not run two engines against the same database or keep two active copies of an identity.
