# Vena client

The Git root here is `sato942/vena`. Rook and Vena Guard have their own repository. Keep the client independent of the parent directory. Check tracked and untracked changes before editing.

Start with [the project guide](README.md). The repository root builds the offline demo. Use `live/build.ps1` to assemble the standalone Windows client, `desktop/build.ps1` for the Desktop connector and `shared/build.ps1` for the disposable two-window lab.

- Prioritize input latency, responsiveness, low idle CPU and memory. Keep disk and network work off the UI thread. Use short labels, warm day and charcoal dark themes and no blue.
- Use fresh synthetic identities for testing. Never test on a personal or moderation profile. Keep passphrases and transfer links out of chats, logs, screenshots, fixtures and Git.
- Desktop owns its profile in shared mode. Preserve authorization, disconnect on lock or profile change and keep the offline checkpoint. The lab must never fall back to a real profile.
- Standalone migration is a move. Preserve offline checks, explicit activation, no replacement and the one-active-copy rule. Never automate deletion of the source.
- Run checks relevant to the change. Distinguish isolated tests, local installations and published releases. Network tests create real relay traffic. Preserve AGPL-3.0-only and third-party notices. Never commit stores, private exports, dependencies or build artifacts.
