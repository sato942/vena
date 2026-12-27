# Vena · Shared test for Windows

Open **Start shared test.exe**. SimpleX Desktop opens on the left and Vena on the right. Both use a new temporary profile called **VenaLab**.

1. Send a short message in **Shared room** from either window. Check that it appears in the other window without refreshing.
2. Close Vena. Send a second message in the test Desktop window. With that window focused, press **F8** to reopen Vena. Press F8 again to disconnect it.
3. Close the test Desktop window to end the session. The launcher removes the temporary files on normal exit. The next launch starts over.

**Only use test data.** No one else is in the initial room. A message may say *Sending* while the group has no other members. The two windows can still see it. Contact exchanges use real SimpleX relays. Avoid real invitations, important conversations, backup imports, profile transfer or changing identities in this test. Nothing is carried forward. Closing Vena discards its unsent drafts.

This local experiment requires SimpleX Desktop 7.1.10 and Eclipse Temurin JDK 25 x64 installed in Program Files. The launcher uses the installed Desktop components under a separate entry point. It cannot attach to a running Desktop window. Keep the `runtime` directory beside the launcher. Do not launch the child executable directly.

## Limits

- Use Vena for direct and group text, replies, search, history, drafts and theme switching. Use the test Desktop window for read status, invitations, membership, reactions and edits. Each window keeps its own selected chat.
- There is no general support for multiple profiles, locked sessions, attachments, calls, or large archives. An access change can end the Vena session. A lost connection never triggers an automatic resend. Check the Desktop history before retrying.
- The launcher does not accept an existing database, passphrase or profile path. It gives the child a fresh Windows data directory and home. Test data could remain in a `VenaLab-<GUID>` temporary directory after a crash. The generated database key is held in process memory. Both apps retain the permissions of the current Windows account.

See the [test record](RESULTS.md) for measured performance and the precise scope of verification.

## Build and verify

Use Windows x64, Blood 0.0.23, Clang 21, MSVC and the Windows SDK. The launcher also needs the specific installed Desktop and JDK above. From the `client/` directory, put yyjson 0.12.0 in `deps/yyjson` and run the following with the compilers on PATH.

```powershell
$env:BLOOD_CC = (Get-Command clang.exe).Source
.\shared\build.ps1 -JsonDirectory .\deps\yyjson -OutputDirectory .\dist\Shared
python -B .\shared\lab\verify.py .\dist\Shared
```

For the existing standalone lab archive, use its extracted root instead.

```powershell
$env:BLOOD_CC = (Get-Command clang.exe).Source
.\source\shared\build.ps1 -JsonDirectory .\source\yyjson -OutputDirectory .\rebuilt
python -B .\source\shared\lab\verify.py .\rebuilt
```

The optional Windows test uses standard Python 3.12, opens two temporary windows and sends two messages in an empty test group. It compiles the test driver separately. No production profile is needed. The manual relay check is described in the test record.

Private, unsigned evaluation build. Vena is AGPL-3.0-only. Source and yyjson notices are included. The installed SimpleX Desktop and Java runtime are separate prerequisites. No SimpleX or JDK binaries are distributed in this archive.
