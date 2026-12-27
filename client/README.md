# Vena

Vena is an experimental Windows client for [SimpleX Chat](https://simplex.chat/). It uses Blood for the interface, a native Windows adapter for drawing and text input, and the SimpleX core for messaging.

**[Download Vena Personal 0.3.0 Beta 1 for Windows x64](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/Vena-Personal-0.3.0-beta.1-windows-x64.zip)** · [Checksums](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/SHA256SUMS.txt)

Extract the entire ZIP and open `Vena.exe`. Keep the `core` folder beside it. This unsigned beta requires the Visual C++ x64 runtime. Try a new profile first.

## Choose how to use Vena

| Goal | Start here |
| --- | --- |
| Use Vena and SimpleX Desktop at the same time | [SimpleX and Vena](desktop/README.md) shares the running Desktop engine. Desktop 7.1.10 must stay open. |
| Use Vena on its own | [Vena Personal](live/README.md) runs its own engine. Create a new identity or move a compatible profile into a fresh setup. |
| Try the interface without a profile | [Offline demo](OFFLINE.md) uses fictional chats. |
| Test the shared engine without personal data | [Two-window lab](shared/README.md) creates a disposable profile. |

**Moving your existing chats?** [Read the migration guide](live/README.md#move-your-chats-to-vena) before you start. Once Vena takes over, keep the old copy stopped. [SimpleX warns that running both copies can break message decryption](https://simplex.chat/docs/guide/managing-data.html#migrate-to-another-device). This preview has no built-in transfer back.

Vena Personal supports direct and group messaging. The source includes [file transfers](live/README.md#files), [group controls](live/README.md#group-controls), a [Guard inbox](live/README.md#guard-inbox) and [Hosting in Settings](live/README.md#hosting). Guard runs independently. Hosting requires a prepared Linux server. Calls, inline media and complete group administration are still missing. See [SDK coverage](../docs/sdk-parity.md) for the current gaps.

## Build from this checkout

Use Windows x64, [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23), Clang 21, the MSVC x64 build tools and Windows SDK. Put the pinned [dependencies](live/README.md#build-from-source) under `deps/`. The scripts check their hashes before compiling. The repository contains source and artwork only.

| Directory | Contents |
| --- | --- |
| `deps/core` | `libsimplex.dll` and `libcrypto-3-x64.dll` from the Windows SQLite core 7.1.7.0 |
| `deps/yyjson` | yyjson 0.12.0 source, header and license |
| `deps/miniz` | miniz 3.1.2 amalgamated source, header and license |

From the repository root, run `cd client` first. All paths here are relative to that folder. Build the standalone client using PowerShell.

```powershell
$env:BLOOD_CC = (Get-Command clang.exe).Source
.\live\build.ps1 -CoreDirectory .\deps\core -JsonDirectory .\deps\yyjson -ArchiveDirectory .\deps\miniz -OutputDirectory .\dist\Personal
```

Open `dist\Personal\Vena.exe` and keep the `core` folder beside it. A plain `blood build` in `client/` builds the **offline demo**.

The [Desktop connector](desktop/README.md#build-from-the-client-directory) and [shared lab](shared/README.md#build-and-verify) also need SimpleX Desktop 7.1.10 and JDK 25. Each uses its own launcher.

## Verification

- [Standalone messaging](live/RESULTS.md) and [migration tests](live/MIGRATION.md) cover disposable accounts and real relay traffic.
- [Shared engine tests](shared/RESULTS.md) cover both windows, delivery and disconnect.
- [Offline measurements](RESULTS.md) cover the sample interface only.

Use disposable profiles for testing. Keep transfer links, profiles and private chat data out of issues, logs and commits.

## License

Vena is licensed under [AGPL-3.0-only](LICENSE). External dependencies retain their own licenses.
