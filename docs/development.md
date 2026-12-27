# Development

Use a virtual environment with Python 3.11+ and `python -m pip install -r requirements.txt`. See the [Windows setup](../README.md#try-the-demo-from-windows-source) for PowerShell. The isolated demo and tests work without an account or native SimpleX installation.

## Compatibility with Rook

Vena Guard keeps the existing profile directories, database names, Docker volume, `ROOK_*` environment variables, Python distribution ID, application ID, pairing and browser storage keys. Both `vena` and `rook` launch the same installation. Existing SimpleX profiles are never renamed on startup. The release tag and download links still refer to the published Rook beta. Before distributing a Vena build, publish its matching source and update the version and release links together.

## Run the checks

```sh
python -m pip check
python -B -m unittest -v
```

The tests use sample messages, temporary databases, simulated SDK responses and a temporary loopback server. To verify delivery or moderation on real devices, use a separate private group with consenting testers. Keep your own accounts and group data out of screenshots and reports.

## Run modes

Run `app.py` with the virtual environment’s Python interpreter. The default address is `127.0.0.1:18473`.

| Option | Behavior |
| --- | --- |
| `--demo-only` | In-memory groups with no connection option. Use this for public demos. |
| `--demo` | In-memory groups with the option to connect the real profile from Settings. |
| `--connect` | Open the local SimpleX profile and start in Preview. |
| `--open` | Open a browser or reuse a compatible instance already on the port. |
| `--headless` | Run without opening a browser. |
| `--data-dir PATH` | Select a [private profile directory](install.md#keep-your-profile). |
| `--check-runtime` | Load the SimpleX SQLite library without opening a profile. |
| `--port 18476` | Use a different loopback port. |

Without a mode flag, the first run opens sample groups. If a saved inbox exists, Vena opens it offline. Use just one connected instance per profile.

## Build the desktop app

Use a clean checkout on [each target system](https://pyinstaller.org/en/stable/operating-mode.html). The following commands use the active Python environment. Use Python 3.12+ for the archive checks.

```sh
python -m pip install -r requirements.txt "pyinstaller>=6.13,<7" "pillow>=11"
python -B tools/build_desktop.py
python -B tools/smoke_desktop.py dist
```

The build writes an archive and SHA-256 file under `dist/`. The smoke check extracts that local build, loads SimpleX and opens an isolated demo on an unused loopback port. Only run it on builds you trust. The desktop app carries the native library and the web assets. Do not put private files in `web/` or the SDK library directory.

The manual [package workflow](../.github/workflows/packages.yml) uses [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) for native builds, a Python wheel, a source archive and a two-architecture Docker OCI archive. It does not publish a release. Before distribution, verify each target, include dependency notices and matching sources, and review platform signing and notarization.

For Python only, `python -m pip wheel --no-deps --wheel-dir dist .` builds the wheel. Install it into its own environment. For local containers, see [Docker setup](install.md#docker). The HTTP health check only confirms that Vena is serving requests. Check the inbox for SimpleX connection status.

## Access checks

The desktop server listens on IPv4 loopback. Compose publishes the container's local port on host loopback and adds a one-use sign-in code. Keep the HTTP interface private. The opt-in listener uses [HTTPS and separate sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) with a host-only cookie. Start with the [device setup](install.md#use-another-device). Run `python -B -m unittest -v test_access` with OpenSSL on PATH to include the temporary-certificate test.

## Source links

`project.py` identifies the public repository and version. The source link points to the matching Git tag, so it stays valid when the default branch changes. Publish the matching source, build scripts and installation instructions at a freely accessible URL. Keep past release tags available.

For a fork, set `REPOSITORY` and `VERSION` before building. Guard uses `guard-` followed by its version as the source tag. The original `v` tags identify the historical Rook releases. For any other layout, set `SOURCE_URL` to the matching source. Run the tests and check **Settings → Source code** and **Test reply** for `/help`.

New bot profiles receive the source link in their short description. Existing profiles keep their saved descriptions on reconnect. When deploying a different build to an existing profile, update its public source link as well. Keep the offer available to anyone who interacts with the bot, including when replies are off. Never include local account data in a source release.

## Build the source archive

```powershell
.\.venv\Scripts\python.exe -B tools\build_release.py
```

The script includes only the files listed in `tools/build_release.py`. Review that list when adding assets or modules. Inspect the resulting archive and test it in an empty folder before distributing it. Never share a zip of your working directory. The `state/` folder contains private account material, even when Live is off.

## Dependencies

The Guard source archive contains the moderation code and web assets. Client sources and Hosting plans are available separately in the same Git repository. The installer fetches these direct dependencies separately.

| Package | Purpose | License declared by the package |
| --- | --- | --- |
| [simplex-chat 7.1.3](https://pypi.org/project/simplex-chat/7.1.3/) | SimpleX bot SDK | AGPL-3.0-only |
| [aiohttp 3.14.5](https://pypi.org/project/aiohttp/3.14.5/) | Local HTTP server | Apache-2.0 AND MIT |
| [segno 1.6.6](https://pypi.org/project/segno/1.6.6/) | Invitation and device QR codes | BSD 3-Clause |

The SDK downloads its native library separately. A fresh installation needs access to PyPI and the SimpleX library releases on GitHub. The direct versions are pinned in `requirements.txt`. Transitive dependencies may change between installations.

The [SimpleX SDK source](https://github.com/simplex-chat/simplex-chat/tree/b7b05a261860395c234528ecb09d31b99d38ec8d/packages/simplex-chat-python) and [native library release](https://github.com/simplex-chat/simplex-chat-libs/releases/tag/core-7.1.3.0) are maintained upstream. The [release manifest](https://github.com/simplex-chat/simplex-chat-libs/blob/core-7.1.3.0/releases.toml) identifies the [native source and build scripts](https://github.com/simplex-chat/simplex-chat/tree/9764699e0fca7c6d226331f3043aadf80ba3a945). Desktop archives include `THIRD-PARTY.txt` with the installed dependency versions, notices and source locations.
