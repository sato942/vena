# Vena shared test · Results

**27 December 2026 · Windows 11 x64 · Ryzen 9 9950X3D · [Start the test](README.md)**

## Decision

**Two simultaneous views worked with a temporary identity.** Both Windows interfaces displayed the same incoming and outgoing direct and group messages without manually refreshing. The stock Desktop process has no connection to the prototype. No existing profile, Rook process, moderation setting or public release was changed.

## How it works

The test loads the installed SimpleX Desktop 7.1.10 libraries and interface in a new Java 25 process. [Desktop's paths](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/apps/multiplatform/common/src/desktopMain/kotlin/chat/simplex/common/platform/Platform.desktop.kt) are redirected for that process tree. The launcher and Java adapter check the new location before opening a store. The host creates one temporary database pair using one random key. There is no migration or file sharing with the user's profile.

The host owns the network connection and primary event receiver. It observes changes in [Desktop's chat model](https://github.com/simplex-chat/simplex-chat/blob/v7.1.10/apps/multiplatform/common/src/commonMain/kotlin/chat/simplex/common/model/ChatModel.kt). A change wakes Vena over inherited anonymous pipes. The native worker batches notifications over 24 ms and reloads the chat list and current history window. The initial request covers 70 items, capped at 700 after loading more. There is no periodic history scan, listening port or second SimpleX engine in Vena.

The child can request the current user, chat list, bounded history and plain text sends including quoted replies. The adapter checks the current session and target. It submits a send once and passes the returned item to Desktop's sent-item handler. This is necessary because a local send returns a command response. The earlier linked mode routed incoming events away from the host. This approach keeps Desktop's receiver in place.

## What was verified

- A new test peer using the SimpleX core from Desktop connected through a private invitation and joined the test group. For both a direct chat and the private group, the test submitted one message through Desktop's send API and one through Vena's native editor concurrently. The peer replied. Each of the three unique texts appeared once in Desktop's active chat model and in peer history. Captures showed messages in both windows. The peer was a separate test process and is unnecessary for running the two views.
- A 20-message incoming batch arrived while the driver typed into Vena. Desktop recorded all 20 items once each. The editor retained all 208 characters. Sustained load remains untested.
- A message sent by the peer while Vena was closed arrived in Desktop. Reopening Vena and selecting the direct chat showed that message and prior history. The first quick reopen exposed a process-exit race. Waiting for the old child on the lifecycle worker fixed it.
- The F8 action disconnected and reopened the view in a test through Desktop's keyboard dispatcher. Synthetic Windows keys directed to an unfocused frame were inconsistent. Use F8 with the test Desktop focused. No system-wide shortcut is installed.
- The launcher test showed both windows and verified that closing the test Desktop exited both, returned code zero and removed its temporary folder. The compact light view rendered at 440 × 790 after a fix to wake the layout code on synchronous resizes. The full views used 1280 × 1400 per window.
- The source smoke test used the packaged adapter and native child. It rejected unsupported commands and invalid chat/history arguments. Blood checking, lint and release compilation passed. The previous standalone distribution stayed in place.

## Responsiveness

| Measurement | Observation |
| --- | --- |
| Packaged launcher to both windows visible | 5.03 seconds in the final layout check |
| Vena window appearing with Desktop already started | 82–120 ms in sample runs |
| 208 synthetic editor dispatches during the incoming batch | 4.80 ms p95, 35.79 ms maximum |
| Private memory after launch, both windows visible | Desktop 518.75 MiB, Vena 21.64 MiB, launcher 1.62 MiB |
| Private memory after the burst | Desktop 579.17 MiB, Vena 27.27 MiB |
| Five minutes minimized, median private memory | Desktop 523.20 MiB, Vena 21.21 MiB, combined 544.41 MiB |
| Five minutes minimized, CPU | Desktop used 3.016 CPU seconds, about 1.01% of one core. Vena had no measurable CPU increase. |

The minimized and burst runs used the test driver in the Desktop process. The standalone launcher was measured separately in the visible run. The test peer and automation driver are excluded. The five-minute run sampled both app processes every five seconds. Editor timing covers synchronous character handling and querying the resulting length. Display presentation and relay delivery are excluded.

The additional view is small. The combined prototype misses the project's 150 MiB and two-second startup goals. Test the cost of Desktop initialization and investigate less expensive change notifications for large chat lists before considering broader use. No long-term reliability, production profile compatibility or lower-end laptop result is claimed.
