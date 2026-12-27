# Install Vena Guard

These instructions cover group moderation. For personal messaging, use the [Windows client guide](https://github.com/sato942/vena/tree/main/client).

**Upgrading from Rook?** Vena Guard is the new name for the moderation bot. Existing profile paths and shortcuts still work. The source checkout provides `Start Vena.cmd` and retains `Start Rook.cmd`.

Use **one** installation per bot. To use an existing bot, [keep its profile](#keep-your-profile) before connecting. For another screen, [pair a device](#use-another-device).

## Desktop

Choose **Guard** on the [Vena 0.3.0 Beta 1 release page](https://github.com/sato942/vena/releases/tag/v0.3.0-beta.1). The desktop builds include Python and SimpleX. Extract the entire archive into its own folder, separate from Vena Personal. Open Vena to see the inbox in your default browser.

| Computer | Archive | Open |
| --- | --- | --- |
| Windows x64 | `Vena-Guard-windows-x86_64.zip` | `Vena.exe` |
| Mac with Apple silicon or Intel | `Vena-Guard-macos-aarch64.zip` or `Vena-Guard-macos-x86_64.zip` | `Vena.app` |
| Linux x64 or ARM64 | `Vena-Guard-linux-x86_64.tar.gz` or `Vena-Guard-linux-aarch64.tar.gz` | `./Vena/Vena` |

The release lists the builds available for this beta and their [checksums](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/SHA256SUMS.txt). These builds have no publisher signature or notarization. If your system blocks the app or your platform has no download, use [Python](#python) or [build from source](development.md#build-the-desktop-app). Linux needs a compatible glibc distribution.

On first launch, try the demo. To connect, choose **Connect SimpleX → Start in preview** and [invite Vena](guide.md#connect-to-simplex). On subsequent launches, choose **Connect SimpleX** to resume. To stop, use **Settings → Quit Vena** on this computer.

## Docker

Download [Vena-source.zip](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/Vena-source.zip), extract it and open a terminal in the folder containing `compose.yaml`. Stop any other Vena using port 18473 first.

```sh
docker compose up -d --build
docker compose exec rook python app.py --pair-local
```

Open [the inbox](http://127.0.0.1:18473/) on the host and enter the code. Run the second command again for a fresh code. The container starts SimpleX in **Preview**, creating a bot profile if the volume is empty. Live moderation and automatic replies start off.

Use `docker compose stop` to stop and `docker compose start` to resume. Keep the `rook-data` volume. **Removing it deletes your bot identity.**

On a server without a browser, run this on your own computer, then open the same inbox link. Replace `user@server` with your SSH login.

```sh
ssh -N -L 127.0.0.1:18473:127.0.0.1:18473 user@server
```

## Python

The wheel keeps the original `rook-simplex` package name. Both `vena` and `rook` start Guard.

Use Python 3.11 or newer in a dedicated virtual environment. Download the [Python wheel](https://github.com/sato942/vena/releases/download/v0.3.0-beta.1/rook_simplex-0.3.0b1-py3-none-any.whl). From the download folder, run these commands.

```sh
python -m pip install ./rook_simplex-0.3.0b1-py3-none-any.whl
vena --demo-only --port 18476
```

This demo cannot connect to SimpleX. Quit it, then run `vena --check-runtime` to download and check the native library. Run `vena` to open the app. Use `vena --headless --connect` to start in Preview without opening a browser.

To install from the source folder, use `python -m pip install .` instead of the wheel command. If you run `python app.py --open` directly, install `requirements.txt` first. That launch method uses the source folder’s `state/`.

## Use another device

Remote access is optional. If you only need the local inbox, skip this section.

**On the host** set up a trusted HTTPS certificate for a hostname your device can reach. Keep port 18473 on [loopback](https://docs.docker.com/engine/network/port-publishing/). Only allow trusted networks or your VPN to reach the separate HTTPS port. Do not forward the local HTTP interface through a public proxy.

For an installed Python app, start Vena with the following options. Replace the hostname and certificate paths. The desktop executable and `python app.py` accept the same flags.

```sh
rook --connect --remote-url https://rook.example:8443 --tls-cert fullchain.pem --tls-key privkey.pem
```

For Docker, place the certificate chain and key in `certs/fullchain.pem` and `certs/privkey.pem`. Grant the container user (UID 10001) read access and keep the key private. Put `ROOK_REMOTE_URL=https://rook.example:8443` with your own hostname in `.env`. Run this command to enable HTTPS on port 8443.

```sh
docker compose -f compose.yaml -f compose.remote.yaml up -d --build
```

**Pair your device**

1. On the host, open **Settings → Pair device**.
2. Scan the QR code or open the displayed address. Enter the separate code within five minutes.
3. On the device, choose **Settings → Install Vena** if offered, or use the browser’s **Add to Home Screen** option. Some browsers ask you to pair again when you first open the installed app.

Only pair devices you trust. They can read the inbox, change groups and enable Live. A code works once. Sign-in lasts up to 12 hours or until Vena restarts. Choose **Sign out** to end one session. On the host, **Settings → Pair device → Disconnect all** revokes all remote sessions and any unused device code.

The [installed web app](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable) still needs the host. Its offline page stores no chat data. To turn off HTTPS, restart without the remote options or run `docker compose -f compose.yaml up -d`.

## Keep your profile

| Launch method | Private data |
| --- | --- |
| Source or Start Vena.cmd | `state/` next to `app.py` |
| Installed app on Windows | `%LOCALAPPDATA%\Rook` |
| Installed app on macOS | `~/Library/Application Support/Rook` |
| Installed app on Linux | `$XDG_DATA_HOME/rook` or `~/.local/share/rook` |
| Docker | `/data` in the `rook-data` volume |

Vena keeps the existing Rook folder names so reconnecting uses the same SimpleX profile. Stop Vena and back up the entire folder before changing installations. To reuse a profile, copy its contents into the new empty data folder, or pass `--data-dir` with the original folder’s absolute path. The command-line path overrides `ROOK_DATA_DIR`. Keep the original filenames and restrict access to the account running Vena. Never run two copies of the same identity.
