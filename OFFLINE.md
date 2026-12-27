# Vena · Blood desktop prototype

Open **Vena.exe** on Windows x64. Everything in the window is fictional. Try a reply in **#general**, leave a draft in another room, then return. Click the landscape to enlarge it. The **V** opens direct messages. Press **F1** for shortcuts and the optional message simulation.

This is an offline interface experiment. Closing the window clears all edits, drafts, bookmarks, reactions and simulated messages. The portable app has no network client, account login, bot controls or background service. It neither opens an existing SimpleX profile nor needs Guard running.

## Try it

| Action | Control |
| --- | --- |
| Switch communities or open direct messages | Left rail or Ctrl 1 to Ctrl 4 |
| Find a person or room | Ctrl K, then arrows and Enter |
| Search the current conversation | Ctrl F |
| Reply, save or add a heart | Hover over a message |
| Find a saved message | Bookmark in the room header |
| Send locally | Enter or the send arrow |
| Post the sample photo | Plus beside the composer, then confirm |
| Toggle the member list | Ctrl U in a room |
| Switch between warm day and dark themes | Ctrl L |
| Jump to the next or previous chat | Ctrl Down or Ctrl Up |
| Return to the latest message | Ctrl End |
| Close a panel or cancel a reply | Esc |

**Test the feel.** Open F1 and start the simulation. It adds 20 local posts per second to the currently open conversation. Scroll up, type a draft, change rooms and return. The simulation stops from F1, at the per-session limit of 10,000 simulated posts or on exit. For a larger starting history, run `Vena.exe --stress`. That loads 100 rooms with 1,000 posts each. The standard demo includes read-only announcements and a simulated invitation.

**Limits.** The composer is single-line. Search folds ASCII case and matches other characters literally. The plus button uses one built-in picture. Community organization and member roles are illustrative. The custom-drawn panels have limited keyboard and screen-reader coverage. Real messaging, persistent storage, account migration, hosting and Guard integration are outside this build.

## Build

Use the [Blood 0.0.23 Windows x64 release](https://github.com/anomalyco/blood/releases/tag/v0.0.23) with Clang 21, MSVC build tools and the Windows SDK. The compiler needs a Clang version that supports `#embed`. Run in this directory with `blood` and `clang` on the path.

```powershell
$env:BLOOD_CPU = 'x86-64'
$env:BLOOD_CC = (Get-Command clang.exe).Source
blood check
blood lint
blood test
blood build --release -o Vena.exe
```

The app uses Windows Direct2D, DirectWrite, WIC and the Visual C++ x64 runtime. Blood, Python, a browser and the graphics generator are unnecessary to run the compiled demo. The executable is unsigned. The portable source bundle includes the AGPL-3.0-only license.

| Files | Responsibility |
| --- | --- |
| `model.blood`, `actions.blood` | Room state, local sends, drafts, search, replies and actions |
| `ui.blood`, `screen.blood`, `timeline.blood`, `panels.blood` | Appearance, responsive layout, variable-height history and panels |
| `main.blood`, `host.blood`, `window.cpp` | Blood event loop, bindings and Windows adapter including a native text field |
| `verify.blood` | Interaction checks in a hidden window |
| `app.png`, `mark.svg`, `art.png` | Embedded Vena artwork and brand mark. `art.cjs` rebuilds the sheet with Playwright and local Chrome if the artwork changes |
| `core.h` | Empty hooks in the portable app |
| `lab/` | Separate offline engine experiment and WebView2 comparison code |

## Reproduce the checks

The GUI executable returns a process exit code. PowerShell can wait for it with `Start-Process`.

```powershell
foreach ($mode in '--verify','--verify --compact','--verify --narrow','--verify --light','--verify --light --narrow') {
    $p = Start-Process .\Vena.exe -ArgumentList $mode -PassThru -WindowStyle Hidden -Wait
    if ($p.ExitCode) { throw "Failed $mode with code $($p.ExitCode)" }
}
```

- `--snapshot` writes `Vena.png` in the working directory. Combine it with `--light`, `--compact` or `--narrow`.
- `--bench` writes `timings.csv` there. Each row gives phase, elapsed work in ms and the completion timestamp in ms since entry to the adapter. Phases 0–5 cover startup, arrival, room switch, character, wheel and paced scrolling. A successful run verifies post counts and drafts in all rooms.
- `--stress --idle` closes after five minutes. Use an empty output folder for measurements.
- `./lab/run.ps1` creates a fresh scratch build, records private bytes, working set and CPU, and prints its directory. The optional `-CoreDirectory` accepts a folder containing the two pinned SQLite core DLLs. Only this test build can run the local engine checks. `-Idle` measures the quiet interval instead of the burst.

See [the measurements](RESULTS.md) before drawing conclusions about a full messenger.
