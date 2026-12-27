# Vena Hosting

Run any combination of three services on an existing x86-64 Linux server. Each has its own Docker Compose project and persistent volumes. Your chat client and Guard keep separate identities. The operator command runs once per SSH request. It opens no admin port.

| Service | Who can connect | What remains after a stop |
| --- | --- | --- |
| Messaging | [SMP](https://simplex.chat/docs/server.html) on TCP 5223 | Identity, configuration and state |
| Files | [XFTP](https://simplex.chat/docs/xftp-server.html) on TCP 443 | Identity, configuration, state and uploaded files |
| Guard | Loopback only on TCP 18473 | A separate bot profile, rules and review history |

## Prepare one host

Use Python 3.11 or newer, local Docker Engine 28+ at `/usr/bin/docker` with the default Unix socket and the Compose plugin. The test machine used Debian 13. Keep this computer online. Review who can access Docker. Anyone with administrator access to Docker can access the services' private data.

1. Put a reviewed copy of this repository in `~/vena` on the server. Use a dedicated operator account. Keep the source tree and Docker configuration writable only by trusted administrators.
2. Set up SSH key access and verify the host key independently. Use a dedicated key restricted on the server to the command below. Replace the path with the operator's actual home and append that key's public part on the same line in `~/.ssh/authorized_keys`. See [OpenSSH key restrictions](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT).
   ```text
   restrict,command="python3 -I -B /home/operator/vena/hosting/agent.py" ssh-ed25519 YOUR_PUBLIC_KEY
   ```
3. From the server checkout, try this read-only check. It reports Docker disk space and only services previously installed by this operator.
   ```sh
   printf '%s\n' '{"op":"status"}' | python3 -I -B hosting/agent.py
   ```

Keep the operator key private. Its holder can install and interrupt all three services and retrieve private relay addresses. Remove the key from the server to revoke future access. Guard browser sign-in and room grants are separate.

## Connect Vena Personal

1. Use the Windows OpenSSH client to verify the host key and set up key authentication for the operator. The preview requires the Windows system OpenSSH client, a known host on port 22 and an available public-key identity. It skips SSH configuration files, prompts, agent forwarding and port forwarding.
2. In standalone Vena, open **Settings → Hosting**. Enter `operator@host` using the actual username and hostname. Choose **Check host**. This is read-only.
3. Choose **Messaging**, **Files** or **Guard**. For Files, click **File limit** to cycle through the available quotas. Choose **Review setup** and check the host and network exposure. Only the final install button makes changes.
4. Choose **Refresh** to check progress. Selecting an installed service shows its controls. For a listening Messaging or Files server, open **Private address**. **Check this profile** compares the server address with the active Personal profile. **Copy address** places a password on the Windows clipboard. Clear the clipboard after use.

The profile comparison runs locally. Only the service name goes to the operator with the address request. Matching requires the exact saved address, including the server fingerprint, password and host. An alternate address or explicit default port can differ even when it points to the same server. The enabled result checks both server and operator settings. It leaves the profile unchanged. Check delivery separately.

Closing Settings forgets the selected login. It does not stop a service or cancel a change that has reached the server. Reconnect to check the outcome. No host connection runs at chat startup.

## Service checks

Select an installed service and choose **Checks**. **Refresh checks** reads the host again. The time is local to your PC. The port binding and Docker restart count come from the selected container. Older operators may show **Unknown**.

- **Listening** means a local TCP connection succeeded. **Responding** means Guard passed its container health check. Current hosted builds launched with `--connect` require an open chat controller. Older builds checked only the web server. Verify actual delivery and moderation separately.
- **Check host** opens the problem directly. Vena hides that service’s controls if its saved configuration, container identity, storage or port mapping cannot be verified. Keep the existing volumes intact and check the original setup on the host. Other verifiable services remain accessible.
- If the host itself fails its SSH or Docker check, reconnect after fixing the host. A failed refresh leaves the previous check time visible.

Checks use a short list of known problems. They omit container logs, raw health output, environment variables and private connection addresses.

## Review changes

For a local test use `127.0.0.1`. It only works on the Linux host. A DNS name publishes the selected TCP port on **all IPv4 interfaces**. Verify that its single public IPv4 record points to this host. Review the firewall and [Docker port exposure](https://docs.docker.com/engine/network/port-publishing/) first. Vena checks DNS and port availability. It cannot verify routing, firewall rules or external reachability. No DNS records or firewall rules are configured by Vena.

Messaging and Files use the upstream SimpleX 7.2.1 images pinned by digest in [agent.py](agent.py). They generate their own server identities and separate random passwords. Messaging uses the [manual configuration](https://github.com/simplex-chat/simplexmq/blob/stable/scripts/docker/docker-compose-smp-manual.yml) without a public website. Files uses the [XFTP container](https://github.com/simplex-chat/simplexmq/blob/stable/scripts/docker/docker-compose-xftp.yml) and the chosen upload quota. Keep their addresses private. Anyone with a copy can use the service. A copied address does not change any profile's network settings.

Guard builds from [the reviewed source list](../tools/build_release.py). It starts in Preview. For separate browser administration, use a trusted shell account and a private tunnel to the loopback port. In `~/.local/share/vena-host/guard.json`, use `deployment` when populated and `project` otherwise. Substitute that value for `PROJECT` in `docker exec PROJECT-guard python app.py --pair-local` and [sign in to Guard](../docs/install.md#docker). Never publish its local port.

Each change receives a two-minute review. Installation checks disk space, DNS and the proposed Compose configuration again before creating anything. A stop keeps the container and volumes. Restarting Guard turns off live moderation, replies and alerts. If a connection drops, refresh before retrying. The server may have finished the change.

Keep `~/.local/share/vena-host/` and all volumes together. These files identify the installed projects. Do not remove volumes, delete manifests or start another copy of a bot identity. An incomplete install with existing volumes requires manual inspection.

## Update or roll back

1. A trusted administrator puts a reviewed Vena checkout on the server. **Refresh** compares the installed build with the checkout's pinned relay images or Guard source files. No automatic downloads or restarts occur during this check. A different build can be older.
2. Stop the service and [back it up](#back-up-a-stopped-service). Verify an off-host recovery copy before continuing. Choose **Update**, compare the two versions and select **Prepare update**. Both containers stay stopped. The original project still owns the data.
3. Select **Start** to activate the selected version. Verify the private address and delivery, or check Guard's profile and Preview inbox. Re-enable live moderation, replies and alerts separately if needed.
4. To switch back, stop the service if necessary. Choose **Roll back**, review the target, then choose **Start** separately. This selects the previously parked container. All writes to the shared data remain. Rollback cannot reverse a migration or restore deleted messages.

Before first activation you can return to the original container. After activation, both containers must declare the same compatible storage format. Older installations without format labels cannot switch back after activation. When changing database formats, maintainers must change the corresponding `FORMATS` entry in [the operator](agent.py) unless both versions can safely use each other's data.

Only the latest previous container appears in Hosting. Older containers or interrupted builds can remain on disk. Inspect them on the host before any cleanup. Keep the storage owner, selected container, previous container and all volumes intact. Never start a parked container manually. A failed connection during preparation calls for a refresh and a check of both containers before retrying.

## Back up a stopped service

1. Use Python 3.11 or newer and GnuPG on Linux. From a trusted computer, export **one public** encryption certificate with `gpg --armor --export FINGERPRINT`. Keep the matching private key on your recovery computer. Verify the fingerprint separately. Install only the public export as `~/.local/share/vena-host/backup-recipient.asc` under the operator account.
2. In **Settings → Hosting**, choose the service and stop it when downtime is acceptable. Guard starts in Preview after a restart. Stopping Messaging or Files can interrupt delivery.
3. Choose **Back up on host**. Check the SSH login, service and full recipient fingerprint. Choose **Create backup**. The service stays stopped. Start it separately when ready.
4. Check the new folder in `~/.local/share/vena-host/backups/`. Securely copy the whole folder off the host using a trusted administrator account. Preserve the folder name. The restricted SSH command cannot export or restore backups. A copy kept only on the same drive cannot protect against losing the host.

The operator streams [Docker volume contents](https://docs.docker.com/reference/cli/docker/container/cp/) to [GnuPG with the reviewed public key](https://www.gnupg.org/documentation/manuals/gnupg/GPG-Key-related-Options.html). The encrypted manifest includes the service configuration and checksums of its encrypted volumes. The folder name reveals the service and creation time. Keep a trusted independent record of the manifest checksum. Anyone with the public certificate could create a new encrypted archive. Recover only copies from a trusted source.

Allow space for a complete copy, including uploaded files, and at least 512 MiB of headroom on the backup drive. The operator limits output and allows about 450 seconds to copy data. Large volumes may exceed this window. If the connection breaks, inspect the host before retrying. Only complete directories appear in Hosting. A partial folder is not a recovery point. There is no automatic retention policy.

### Recover offline

On the trusted recovery computer, verify the manifest against your independent record. With the private key available to GnuPG, run this command from the repository. Choose a **new** destination on protected storage.

```sh
python3 -I -B hosting/backup.py /path/to/BACKUP_FOLDER /path/to/NEW_DIRECTORY
```

The command checks the encrypted volume checksums, decrypts the files and checks archive paths and types. It leaves a service JSON file and one plaintext tar archive per volume in a private directory. It does not talk to Docker or activate a profile. Keep the recovered files private.

### Restore on a replacement host

Use a trusted, prepared server without an existing installation of that service. Keep the original stopped and disable automatic starts there. Check the age of the backup. Changes after the backup will be missing. Never operate two copies of the same identity.

1. On the recovery computer, review the private directory produced above. Use the same reviewed Vena source on both computers. The review reads files locally and makes no Docker changes.

   `python3 -I -B hosting/restore.py /path/to/NEW_DIRECTORY`

2. Check the service, hostname, build and file counts. Keep the review code separately. It binds the files, configuration and target build to your review. You still need the independent manifest check above.
3. Transfer the recovered directory securely to the replacement operator. Keep it owned by the operator with mode `0700`. Leave the decryption key on the recovery computer. The recovered files contain plaintext credentials and private data.
4. To prepare the replacement in Vena, place the directory in the service’s fixed location below. Keep `~/.local/share/vena-host` private with mode `0700`. Use an empty location and put the JSON and tar files directly inside the service directory. Only prepare the directory when you intend to allow a restore.

   | Service | Private directory on the replacement host |
   | --- | --- |
   | Messaging | `~/.local/share/vena-host/restore-smp` |
   | Files | `~/.local/share/vena-host/restore-xftp` |
   | Guard | `~/.local/share/vena-host/restore-guard` |

5. Open **Settings → Hosting** on the replacement host. Select the uninstalled service, choose **Restore** and paste the review code from step 2. Select **Review restore**. Check the login, service, name, build, file count and any file limit. Choose **Restore** to prepare fresh, stopped storage. The operator checks the code again against the current files. An expired review, altered files or an existing service will prevent restoration.
6. Confirm **Stopped**. Check the host, DNS, ports and original service again. Review **Start** separately. Verify the previous private address or Guard profile and test delivery. Guard starts in Preview. Protect the recovered plaintext directory until you can safely retire it.

For local staging without Personal, run the following command on the replacement server after step 3. Then continue with step 6.

   `python3 -I -B hosting/restore.py /path/to/NEW_DIRECTORY --stage REVIEW_CODE`

Staging creates a fresh project with restart disabled. The tool checks the empty volumes, imports ordinary files and directories, then compares file contents, owners and permissions through Docker before registering the service. It refuses existing service manifests or an active source using the original local volumes. It cannot detect a copy running on another computer. If staging is interrupted, inspect the replacement host before retrying. Never start an incomplete container. The restricted SSH command accepts a review code for a prepared directory. It has no upload, arbitrary path or decryption option.

## Verification

The restore exercise below used the operator’s `plan` and `apply` requests for all three services, rejected a repeated restore and checked the stopped state before a separate start. A separate subprocess test supplied a temporary home and a simulated Messaging backup to the isolated `python3 -I -B` operator entry point for a read-only plan. The Windows screens used fixture responses. No cross-machine SSH restore has been tested.

The Debian `python3 -B hosting/lab.py --restore --delivery` exercise stopped three disposable originals, backed up 64 Messaging files, 57 Files service files and 3 Guard files and prepared separate replacements. Both private addresses matched after activation. Guard reopened an empty inbox in Preview. A fresh SDK exchange delivered a message and all 393,216 file bytes after the switch. All six disposable projects were removed. Both sets used the same local Docker daemon. A second machine, public DNS and a production profile were outside this test.

The first trial showed why the volume directory itself matters. Docker copied file owners correctly while leaving the root of an empty volume owned by root. Guard could serve HTTP but could not enter Preview. Staging now uses the image's empty directory and checks its ownership and permissions before copying any files.

The combined `--updates --restore --delivery` run also passed with the stronger Guard health check. Each service completed a version switch and rollback before backup. Messaging and Files delivered a fresh SDK message and matching file both before and after restoration. The test removed its temporary projects.

The Debian lab changed the expected Messaging port in the test process while all three loopback services were running. The operator isolated the port mismatch and still reported the Files listener, Guard health, bindings and restart counts. The actual mapping stayed intact. SDK message delivery and byte-for-byte file transfer passed afterward. Isolated tests also covered malformed configuration, an unrecognized container, a memory-related stop, a paused container and a failed health check.

`python3 -B hosting/lab.py --updates --backups --delivery` prepared, activated and rolled back disposable containers for all three services. Guard used two different source builds. Messaging and Files used two references to the same pinned 7.2.1 image per service. This covered container replacement and identity continuity, leaving cross-version relay migrations untested. Both private addresses matched after replacement and rollback. Guard's empty Preview inbox reopened on both builds. Message delivery and byte-for-byte file transfer passed after rollback. These tests used local Docker and exercised the operator directly. The Windows SSH path to a remote operator remains unverified.

`python3 -B hosting/lab.py --backups --delivery` also creates disposable GnuPG keys, tests encrypted copies of all three stopped services and imports recovered archives into fresh, isolated volumes. The Debian 13 run compared contents, owners and modes for 53 Messaging files, 49 Files service files and 3 Guard files. Every recovery container remained in the created state. Altered archives and attempts to reuse a recovery directory were refused. The original disposable services then restarted and passed delivery. This exercise used small volumes and an empty Guard inbox. Remote SSH backup and large uploads remain untested.

Run `python3 -B -m unittest -q hosting.test_agent` from the repository root. For a real disposable Docker exercise, run `python3 -B hosting/lab.py --include-guard`. This downloads images and dependencies as needed and creates a temporary Guard identity with real SimpleX connectivity. It uses random loopback ports and temporary manifests. It removes its own test projects, volumes and local Guard image. Pulled base images and build cache can remain.

Debian 13 with Docker Engine 29.8 and Compose 5.5 passed install, stop, start and independent restart for all three services. The test compared private addresses across restarts and signed in to check Guard's empty Preview inbox. **Listening** means the local TCP port accepted a connection. **Responding** means Guard passed its HTTP health check. Neither verifies end-to-end message delivery or file transfer.

For a real transfer test run `python3 -B hosting/lab.py --delivery`. This includes the three-service exercise and creates two additional disposable SDK profiles inside a temporary client container. It reuses the test Guard image for its SDK dependencies. The test client has its own temporary storage, with no bot volume or Docker socket. An internal network limits it to the two temporary servers. The lab checks the selected servers on both profiles, connects them, compares a random message, waits for the XFTP upload and receive events and compares all 393,216 bytes. This passed on Debian 13. The test uses container addresses and does not verify public DNS, Internet routing or the Windows chat interface.
