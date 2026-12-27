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
4. Choose **Refresh** to check progress. Selecting an installed service shows its controls. **Copy private address** asks before placing a password on the Windows clipboard. Clear the clipboard after use.

Closing Settings forgets the selected login. It does not stop a service or cancel a change that has reached the server. Reconnect to check the outcome. No host connection runs at chat startup.

## Review changes

For a local test use `127.0.0.1`. It only works on the Linux host. A DNS name publishes the selected TCP port on **all IPv4 interfaces**. Verify that its single public IPv4 record points to this host. Review the firewall and [Docker port exposure](https://docs.docker.com/engine/network/port-publishing/) first. Vena checks DNS and port availability. It cannot verify routing, firewall rules or external reachability. No DNS records or firewall rules are configured by Vena.

Messaging and Files use the upstream SimpleX 7.2.1 images pinned by digest in [agent.py](agent.py). They generate their own server identities and separate random passwords. Messaging uses the [manual configuration](https://github.com/simplex-chat/simplexmq/blob/stable/scripts/docker/docker-compose-smp-manual.yml) without a public website. Files uses the [XFTP container](https://github.com/simplex-chat/simplexmq/blob/stable/scripts/docker/docker-compose-xftp.yml) and the chosen upload quota. Keep their addresses private. Anyone with a copy can use the service. A copied address does not change any profile's network settings.

Guard builds from [the reviewed source list](../tools/build_release.py). It starts in Preview. For separate browser administration, use a trusted shell account and a private tunnel to the loopback port. On the host read the project name in `~/.local/share/vena-host/guard.json`. Use `docker exec PROJECT-guard python app.py --pair-local` with that project name and [sign in to Guard](../docs/install.md#docker). Never publish its local port.

Each change receives a two-minute review. Installation checks disk space, DNS and the proposed Compose configuration again before creating anything. A stop keeps the container and volumes. Restarting Guard turns off live moderation, replies and alerts. If a connection drops, refresh before retrying. The server may have finished the change.

Keep `~/.local/share/vena-host/` and all volumes together. These files identify the installed projects. Do not remove volumes, delete manifests or start another copy of a bot identity. An incomplete install with existing volumes requires manual inspection. There is no automatic replacement, upgrade or backup workflow yet.

## Verification

Run `python3 -B -m unittest -q hosting.test_agent` from the repository root. For a real disposable Docker exercise, run `python3 -B hosting/lab.py --include-guard`. This downloads images and dependencies as needed and creates a temporary Guard identity with real SimpleX connectivity. It uses random loopback ports and temporary manifests. It removes its own test projects, volumes and local Guard image. Pulled base images and build cache can remain.

Debian 13 with Docker Engine 29.8 and Compose 5.5 passed install, stop, start and independent restart for all three services. The test compared private addresses across restarts and signed in to check Guard's empty Preview inbox. **Listening** means the local TCP port accepted a connection. **Responding** means Guard passed its HTTP health check. Neither verifies end-to-end message delivery or file transfer.

For a real transfer test run `python3 -B hosting/lab.py --delivery`. This includes the three-service exercise and creates two additional disposable SDK profiles inside a temporary client container. It reuses the test Guard image for its SDK dependencies. The test client has its own temporary storage, with no bot volume or Docker socket. An internal network limits it to the two temporary servers. The lab checks the selected servers on both profiles, connects them, compares a random message, waits for the XFTP upload and receive events and compares all 393,216 bytes. This passed on Debian 13. The test uses container addresses and does not verify public DNS, Internet routing or the Windows chat interface.
