# Vena desktop measurements

**Windows x64, 27 December 2026** · [Run the prototype](OFFLINE.md)

**Keep evaluating the native client.** The portable app stayed responsive with a large local history on this machine. The Windows adapter let us use Blood for state, actions and layout while keeping the download small. The test does not establish visible latency or live SimpleX performance. Guard was outside the experiment.

## Release build

The portable `Vena.exe` weighs **335,360 bytes**. SHA-256 is `29501ECF61701C0E060005206ED89D85ACE17689CBF7BD854EF423EDD4F218EA`. It embeds the artwork. Windows provides the drawing and editing APIs. The system already had the x64 Visual C++ runtime. There is no bundled WebView, Python interpreter or SimpleX library.

- Windows 11 x64, Ryzen 9 9950X3D, 192 GiB RAM, RTX 5090. Software Direct2D and DirectWrite, 1380 × 894 logical pixels at 100% in the benchmark. No GPU allocation measurement.
- [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) build `5451f8f8`, store `ce5d0f30`. The compiler ZIP matched SHA-256 `5db3eb5c56217271f373b0000e5e6f8943a2eb22bf043af9d9da8aa95a2869dc`. Clang 21.1.1, Visual Studio 18 build tools, `BLOOD_CPU=x86-64`, `blood build --release`.
- An initial standalone counter using Blood's UI package held around 139 MiB private memory after settling on this system. That prompted the native adapter experiment. It was a feasibility check with a different program and build, so it cannot rank the toolkits.

## Offline stress run

Each final executable loaded **100 rooms × 1,000 posts** in memory with longer text every 17th post. For ten seconds it processed 200 synthetic arrivals, 200 room changes, 200 individual Win32 character messages and 200 scroll inputs. It then drew 360 additional scroll steps scheduled at 60 Hz. Every run exited successfully after checking for all 100,200 posts and two typed characters per draft in every room.

| Measurement | Portable UI | Lab with core | Lab with smaller heap settings |
| --- | ---: | ---: | ---: |
| First offscreen frame | 139 ms | 296 ms | 70 ms |
| Arrival p95 | 6.11 ms | 4.14 ms | 3.31 ms |
| Room switch p95 | 5.28 ms | 3.67 ms | 2.76 ms |
| Character p95 | 4.65 ms | 3.09 ms | 2.57 ms |
| Wheel p95 during burst | 4.32 ms | 3.07 ms | 2.20 ms |
| Paced scroll drawing p95 | 4.33 ms | 8.31 ms | 3.18 ms |
| Longest gap between paced scroll completions | 19.34 ms | 22.91 ms | 18.74 ms |
| Scroll draws over 16.67 ms | 0 of 360 | 0 of 360 | 0 of 360 |
| Worst non-startup action | 8.32 ms | 10.78 ms | **55.64 ms** |
| Peak sampled private memory | 62.44 MiB | 149.35 MiB | 97.73 MiB |
| Peak sampled working set | 73.82 MiB | 128.80 MiB | 128.59 MiB |
| CPU seconds over roughly 16 s | 6.45 | 9.00 | 5.02 |

One sequential run per configuration. Nearest-rank p95 measures work from dispatch through offscreen drawing including the native text field. The benchmark forces a full frame even for character changes. The normal editor can redraw just its own text. Startup begins inside the Windows adapter and excludes process creation. The engine starts concurrently. No cache flush, display scanout, desktop compositor, physical keyboard or network delivery was measured. Run order and scheduling varied. A faster row does not prove that loading an engine increased speed.

**Frame pacing matters.** An earlier sleep-based test produced completion gaps up to 32.59 ms in the portable UI. A process-local high-resolution waitable timer reduced the longest gap to 19.34 ms in the final check. The number of actual missed display frames remains unknown. The smaller engine configuration showed one 55.64 ms character stall despite its low p95. The cause is unconfirmed. Repeat with real input and sustained traffic before choosing those settings.

**Idle.** Two five-minute offline checks during development, before the final drawing optimizations, ended at 48.99 MiB private for the interface and 138.68 MiB with the standard core. CPU time increased by 0 and 0.39 seconds respectively between approximately 5 and 300 seconds. That is below the clock's measurable change for the UI and about 0.13% of one core for the engine run. Connected idle behavior is unknown.

## Separate SimpleX experiment

The test build loaded the SQLite `core-7.1.3.0` binaries used with `simplex-chat==7.1.3`. [The runner](lab/run.ps1) records both file hashes. On a worker thread the test created a unique temporary store, checked for `noActiveUser`, created a fictional local user, verified the active profile, checked an empty receive timeout and closed the store. It released returned buffers with UCRT and removed its own temporary files. Both configurations passed. There was no start-chat command, relay, personal account, real group, incoming network event, bot operation or user message.

The standard test used `-A64m -H64m` from the installed Windows SDK. The smaller test used `-A4m -H16m` only in the lab process. These Haskell runtime parameters do not impose a hard memory cap. The portable executable has empty engine hooks. The two DLLs would add about 149.61 MiB extracted using the existing binaries.

## System webview comparison

A separate optimized x64 WinForms host ran the existing offline HTML layout with WebView2 159.0.4402.78 and SDK 1.0.3650.58. It used a separate browser data folder. [The host](lab/baseline.cs) and [workload](lab/baseline.js) are included. Build with the .NET Framework C# compiler, reference the SDK's Core and WinForms assemblies, and put them beside the executable with its x64 loader, `baseline.js` and the browser example named `layout.html`.

The same synthetic post bodies, starting counts and 200 arrivals were used. The host verified 100,200 total messages and a draft in every room. Across six processes it peaked at **329.8 MiB** private memory. The first scripted layout reported at 919 ms. The p95 room switch through DOM layout was 8.9 ms. This comparison used the earlier HTML design, 50 rendered rows, synthetic string replacements and a different navigation structure. It excludes paint and composition. The results support investigating memory use further. They cannot establish an end-to-end speed ranking.

## Evidence and remaining work

The local bundle includes raw CSV files in `measurements/`. The frame files use the phase numbers in the [run guide](OFFLINE.md). Native memory rows contain elapsed seconds, private MiB, working set MiB and CPU seconds. Webview memory rows contain elapsed seconds, private MiB, CPU seconds and process count. The earlier quiet runs are labeled `idle`. No private profile data is included.

Three Blood tests passed and lint reported zero findings. The hidden window checks exercised the native input, hit regions, navigation, search, reply, save, reaction, photo post, invitation, read-only chat, theme toggle, simulated arrivals and scroll retention. Checks ran at 1380 × 894, 950 × 894 and 420 × 820, with day-mode repeats at desktop and narrow sizes. Screenshots cover the drawing surface. The live operating system caret and window chrome are outside those captures.

**Next experiment.** On a slower laptop, measure from real keystroke to displayed text, sustained scrolling, accessibility, DPI changes and an actual cold launch. Use a separately authorized test group for live delivery, reconnection and event ordering. Keep personal and moderation identities separate.
