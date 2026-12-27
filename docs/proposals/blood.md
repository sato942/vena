# Evaluating Blood for Vena

**27 December 2026 · Windows x64** · [Real messaging preview](../../client/live/README.md) · [Live exchange results](../../client/live/RESULTS.md) · [Earlier offline results](../../client/RESULTS.md) · [Browser comparison](client-layout.html). Guard remains a separate Python service.

**Question to answer** — Can a small Blood desktop app keep typing and room switching responsive while the real SimpleX core receives messages, without exceeding the [desktop resource targets](desktop-client.md#performance-first)?

## Why try it

[Blood](https://blood-lang.org/) compiles to native code, has no garbage collector and offers typed effects and model checking. Its [UI library](https://github.com/anomalyco/blood/blob/v0.0.23/pkg/ui/README.md) provides GPU drawing and virtual lists. That gives us a way to draw the visible portion of a long conversation. Variable-height messages, quoted replies, resizing and prepending older posts are the behaviors worth measuring.

The [C interface](https://github.com/anomalyco/blood/blob/v0.0.23/docs/guide/ffi.md) suggests a path to the existing SimpleX chat engine. If that works, the personal client could run without shipping a separate Python interpreter or bundled browser. The language's published search, parsing and WebAssembly benchmarks do not establish desktop performance.

## Evidence and uncertainty

| Area | What was reviewed | What we still need to learn |
| --- | --- | --- |
| Toolchain | [Blood v0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) is a pre-alpha release. Compatibility may change before 1.0. | Can a pinned checkout build a reproducible release and survive a toolchain upgrade at reasonable cost? |
| Windows | The [Windows guide](https://github.com/anomalyco/blood/blob/v0.0.23/docs/windows-bootstrap.md) describes experimental support. Compiler checks and desktop UI coverage differ. | Verify the packaged app on Windows x64, including GPU support, DPI changes, text input and suspend/resume. |
| Desktop integration | The [desktop package](https://github.com/anomalyco/blood/blob/v0.0.23/pkg/ui/desktop/README.md) documents gaps in notifications and credential storage across platforms. | Determine what needs an OS adapter. Test keyboard navigation, screen readers, Arabic and mixed-direction text, input methods and clipboard behavior. |
| Linux and macOS | The [UI setup notes](https://github.com/anomalyco/blood/blob/v0.0.23/pkg/ui/README.md) list platform-specific dependencies and Linux GPU memory reservations. | Check each intended target separately. Report GPU allocation, process memory and disk size separately. Keep untested targets labeled as such. |
| Messaging | The installed [Python SDK](../../requirements.txt) uses `simplex-chat==7.1.3` with native `core-7.1.3.0`. Its `simplex_chat/core.py` calls `chat_migrate_init`, `chat_send_cmd` and `chat_recv_msg_wait` and releases returned buffers. | Verify the library exports, calling conventions, buffer ownership, event ordering, shutdown and migration behavior with a disposable profile. |

Keep protocol handling, identity, storage and encryption in the SimpleX core. Blood's [release notes](https://github.com/anomalyco/blood/releases/tag/v0.0.23) warn against production use of its unaudited cryptography and TLS. Avoid moving those responsibilities into the UI.

## Size baseline

In the [Rook 0.2.0 Beta 1 Windows x64 archive](https://github.com/sato942/rook/releases/tag/v0.2.0-beta.1), `libsimplex.dll` and `libcrypto-3-x64.dll` together occupied **30.17 MiB compressed** and **149.61 MiB extracted**. The full ZIP was 44.19 MiB. With the same binaries and compression, a 50 MiB target leaves about 19.8 MiB for the rest of a future client. These are file sizes. Measure runtime memory independently.

## Proposed experiment

1. **Isolate the build.** Record OS, hardware, compiler release, native library version, build flags and required tools. Start with a clean Windows x64 build and a separate test data directory. Review the pinned release and installation requirements before installing anything.
2. **Build one useful screen.** Match the [layout](client-layout.png) with room navigation, a virtualized timeline, a composer and an optional member list. Use the Vena palette and system fonts. Use the same sample messages for the Blood and system webview builds.
3. **Stress the interface.** Run the [shared workload](desktop-client.md#performance-first) on both builds. Exercise 100 rooms, 100,000 stored posts, a 20-post-per-second burst, long messages, scrolling back and rapid room changes. Verify drafts and the reading position survive. Include a quiet interval and an offline startup.
4. **Connect the native engine.** Keep blocking calls off the UI thread. Start with a fresh local profile and verify event handling, error paths, reconnects and clean shutdown. Follow the [interoperability experiment](desktop-client.md#first-working-experiment) with a private test group and consenting participants when live testing is in scope.
5. **Compare release builds.** Use identical inputs, hardware, display settings and the same core. Separate UI-only results from integrated runs. Report cold and warm startup, 95th-percentile input and room-switch latency, missed frames, worst stall, CPU, memory, package size and any platform gaps. Repeat with Guard disconnected and under load.

## Decision

Adopt Blood only if the integrated client meets the usability and resource goals and can be maintained across the intended platforms. If the runtime, desktop support or native binding makes this impractical, retain the same SimpleX core and compare another native toolkit or a system webview. The existing Guard service and user data should require no migration for this experiment.

**Current decision.** Continue evaluating Blood with the native adapter. The connected preview has demonstrated real direct and group messaging, including replies, role changes and restart recovery with disposable identities. See the [live verification record](../../client/live/RESULTS.md). Visible latency, long sessions, official mobile UI interoperability and cross-platform support remain open.
