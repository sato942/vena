# SPDX-License-Identifier: AGPL-3.0-only
"""Opt-in disposable Linux Docker exercise. Never read the operator's manifests."""
import argparse
import contextlib
import hashlib
import http.client
import json
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import time
from unittest.mock import patch

import agent
import backup
import restore


def check(condition, note):
    if not condition:
        raise RuntimeError(note)


def action(kind, verb, **opts):
    request = dict(service=kind, action=verb, **opts)
    proposal = agent.dispatch(dict(op="plan", **request))
    check(proposal["name"] == "127.0.0.1", "Refusing non-local test")
    review = dict(op="apply", ticket=proposal["ticket"], until=proposal["until"], **request)
    try:
        agent.dispatch(dict(review, ticket="invalid"))
    except agent.Check:
        pass
    else:
        raise RuntimeError("Invalid plan accepted")
    report = agent.dispatch(review)
    check("address" not in json.dumps(report), "Address included in status")
    print(kind, verb, "accepted", flush=True)
    return report


def archive_contents(stream):
    files = {}
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for entry in archive:
            if entry.isfile():
                files[entry.name] = (entry.uid, entry.gid, entry.mode,
                                     hashlib.file_digest(archive.extractfile(entry), "sha256").digest())
    return files


def restored_contents(image, path):
    # Rehydrate one throwaway, anonymous volume. Never start a process with
    # access to it, even if the image contains the same SimpleX service.
    target = agent.docker("create", "--network", "none", "--read-only", "--pull=never",
                          "--mount", "type=volume,dst=/restore,volume-nocopy",
                          "--entrypoint", "/bin/false", image)
    check(len(target) == 64 and all(c in "0123456789abcdef" for c in target), "Unexpected fixture ID")
    try:
        with path.open("rb") as archive:
            subprocess.run(["/usr/bin/docker", "--host", agent.SOCKET, "cp", "-a", "-", target + ":/restore"],
                           stdin=archive, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=30)
        with subprocess.Popen(["/usr/bin/docker", "--host", agent.SOCKET, "cp", "-a", target + ":/restore/.", "-"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as cp:
            contents = archive_contents(cp.stdout)
            cp.stdout.read()
            check(cp.wait(timeout=10) == 0, "Could not read offline restore")
        check(agent.docker("inspect", "--format", "{{.State.Status}}", target) == "created",
              "Unexpected restore state")
        return contents
    finally:
        agent.docker("rm", "--volumes", target)


def backup_round_trip(service, folder):
    kind = service.kind
    keyring = folder / ("keys-" + kind)
    keyring.mkdir(mode=0o700)
    keyfile = agent.HOME / "backup-recipient.asc"
    check(not keyfile.exists() and agent.HOME.parent == folder, "Not a disposable key directory")
    gpg = ["gpg", "--no-options", "--homedir", str(keyring), "--batch", "--pinentry-mode", "loopback",
           "--passphrase", ""]
    try:
        subprocess.run([*gpg, "--quick-generate-key", "Vena backup lab", "rsa2048", "encr", "1d"],
                       capture_output=True, check=True)
        keyfile.write_bytes(subprocess.check_output([*gpg, "--armor", "--export"], stderr=subprocess.DEVNULL))
        report = action(kind, "backup")
        tag = next(r["backup"] for r in report["services"] if r["id"] == kind)
        snapshot = agent.HOME / "backups" / tag
        check(all(p.suffix == ".gpg" for p in snapshot.iterdir()), "Unexpected plaintext in backup")
        destination = folder / ("restored-" + kind)
        check(backup.recover(snapshot, destination, keyring) == kind, "Wrong recovered service")
        try:
            backup.recover(snapshot, destination, keyring)
        except FileExistsError:
            pass
        else:
            raise RuntimeError("Existing recovery destination was accepted")
        check(json.loads((destination / (kind + ".json")).read_text()) == service.storage(), "Wrong manifest")
        row = service.inspect()
        check(service.status(row) == "Stopped", "Service started during recovery")
        count = 0
        for name, target in agent.VOLUMES[kind].items():
            actual = restored_contents(row["Image"], destination / (name + ".tar"))
            with subprocess.Popen(["/usr/bin/docker", "--host", agent.SOCKET, "cp", "-a",
                                   row["Id"] + ":" + target + "/.", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as cp:
                expected = archive_contents(cp.stdout)
                cp.stdout.read()
                check(cp.wait(timeout=10) == 0 and actual == expected, "Restored files differ")
            count += len(expected)
        check(count, "No service files found")
        encrypted = snapshot / (next(iter(agent.VOLUMES[kind])) + ".tar.gpg")
        with encrypted.open("ab") as archive:
            archive.write(b"x")
        try:
            backup.recover(snapshot, folder / "reject", keyring)
        except backup.InvalidBackup:
            with encrypted.open("r+b") as archive:
                archive.truncate(encrypted.stat().st_size - 1)
        else:
            raise RuntimeError("Corrupted test file accepted")
        print(kind, count, "files restored offline and matched. Damaged copy refused.", flush=True)
    finally:
        subprocess.run(["gpgconf", "--homedir", str(keyring), "--kill", "all"], check=True)
        keyfile.unlink(missing_ok=True)


def guard_state(row):
    code = agent.docker("exec", row["Id"], "python", "app.py", "--pair-local")
    origin = "http://127.0.0.1:18473"
    headers = {"Origin": origin, "Host": origin[7:], "Content-Type": "application/json"}
    with contextlib.closing(http.client.HTTPConnection("127.0.0.1", agent.BIND["guard"], timeout=6)) as conn:
        conn.request("POST", "/api/login", json.dumps({"code": code}), headers)
        resp = conn.getresponse()
        check(resp.status == 200, "Guard login failed")
        headers["Cookie"] = resp.getheader("Set-Cookie").split(";")[0]
        resp.read()
        conn.request("GET", "/api/state", headers=headers)
        state = json.loads(conn.getresponse().read())
        check(state["mode"] == "preview" and all(not g["live"] for g in state["groups"]),
              "Guard must start in Preview")
        check(not state["cases"] and not state["groups"], "Expected a fresh profile")
        conn.request("POST", "/api/logout", "{}", headers)
        conn.getresponse().read()
        print("guard empty inbox in Preview", flush=True)


def ready(s):
    for _ in range(70):
        row = s.inspect()
        if s.status(row) == ("Responding" if s.kind == "guard" else "Listening"):
            if s.kind == "guard":
                guard_state(row)
                return row["Id"]
            try:
                address = s.address()
            except agent.Check:
                pass
            else:
                check(address.endswith(f"@127.0.0.1:{agent.BIND[s.kind]}"), "Wrong private address")
                return address
        time.sleep(1)
    raise RuntimeError(s.kind + " failed to start")


def test_delivery():
    # Only the two temporary servers share this network with the SDK probe.
    # No host mount, no Docker socket and no route to a fallback provider.
    image = agent.load("guard").label + ":local"
    project = agent.load("guard").project
    net = agent.docker("network", "create", "--internal", project + "_probe")
    peers = []
    try:
        servers = {}
        for kind in ("smp", "xftp"):
            s = agent.load(kind)
            row = s.inspect()
            agent.docker("network", "connect", net, row["Id"])
            peers.append(row["Id"])
            address = s.inspect()["NetworkSettings"]["Networks"][project + "_probe"]["IPAddress"]
            servers[kind] = s.address().split("@")[0] + "@" + address
        source = Path(__file__).with_name("delivery.py").read_text(encoding="utf8")
        result = agent.docker("run", "--rm", "-i", "--read-only", "--cap-drop", "ALL",
                              "--security-opt", "no-new-privileges:true", "--network", net,
                              "--tmpfs", "/tmp:mode=1777,nosuid,nodev", "--log-driver", "none",
                              "--entrypoint", "python", image, "-B", "-c", source,
                              spec=servers, timeout=140, error="SDK probe failed")
        for line in result.splitlines():
            if line.startswith("failed ") and len(line) < 100:
                print("SDK probe", line, flush=True)
            if line in ("protocol xftp", "protocol XFTP", "protocol SMP", "protocol smp"):
                print("SDK offer", line, flush=True)
        check("configured" in result.splitlines(), "Server readback failed")
        check("delivered" in result.splitlines(), "Message delivery failed")
        print("smp sample delivered", flush=True)
        check("matched" in result.splitlines(), "File transfer failed")
        print("xftp sample matched byte for byte", flush=True)
    finally:
        for peer in peers:
            agent.docker("network", "disconnect", net, peer)
        agent.docker("network", "rm", net)


def update_round_trip(s, identity, folder):
    kind = s.kind
    original = s.inspect()
    action(kind, "stop")
    targets = []
    compose = agent.Service.compose

    def track(candidate, *args, **kwargs):
        if "up" in args and candidate.instance != s.project:
            targets.append(candidate)
        return compose(candidate, *args, **kwargs)

    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(agent.Service, "compose", track))
            if kind == "guard":
                clean = folder / "source"
                agent.build_hash(clean)
                with (clean / "project.py").open("a") as source:
                    source.write("\n# Disposable second build\n")
                stack.enter_context(patch.object(agent, "SOURCE", clean))
            report = action(kind, "update")
            candidate = agent.load(kind)
            row = candidate.inspect()
            summary = next(v for v in report["services"] if v["id"] == kind)
            check(summary["staged"] and summary["rollback"] and row["State"]["Status"] == "created",
                  "New container started early")
            check(candidate.project == s.project and candidate.container != original["Id"]
                  and s.inspect()["State"]["Status"] == "exited", "Original container changed")
            if kind == "guard":
                check(row["Image"] != original["Image"], "Guard image did not change")
            action(kind, "rollback")
            check(agent.load(kind).container == original["Id"], "Original was not reselected")
            action(kind, "rollback")
            check(agent.load(kind) == candidate, "Candidate was not reselected")
            action(kind, "start")
            check(ready(candidate) == (candidate.container if kind == "guard" else identity),
                  "Replacement identity changed")
            check(s.inspect()["State"]["Status"] == "exited", "Two active containers")
            action(kind, "stop")
            action(kind, "rollback")
            action(kind, "start")
            check(ready(agent.load(kind)) == identity and candidate.inspect()["State"]["Status"] == "exited",
                  "Rollback failed")
            print(kind, "staging, activation and rollback passed", flush=True)
    finally:
        for target in targets:
            target.compose("down", "--timeout", "20")
            if kind == "guard" and agent.docker("image", "ls", "-q", target.label + ":local"):
                agent.docker("image", "rm", target.label + ":local")
            check(target.inspect() is None, "Test replacement still exists")


def discard(service, folder):
    check(service.bind == "127.0.0.1" and agent.HOME.parent == folder, "Unknown service")
    service = agent.Service(**service.storage())
    args = ["down", "--volumes", "--timeout", "20"]
    if service.kind == "guard":
        args.extend(["--rmi", "local"])
    service.compose(*args)
    if service.kind == "guard" and agent.docker("image", "ls", "-q", service.label + ":local"):
        agent.docker("image", "rm", service.label + ":local")
    check(service.inspect() is None and not agent.docker(
        "volume", "ls", "--filter", "name=^" + service.project + "_", "-q"), "Cleanup failed")
    print(service.kind, "disposable project removed", flush=True)


def cutover(services, folder, delivery):
    originals = {kind: agent.load(kind) for kind in services}
    for kind, service in originals.items():
        action(kind, "stop")
        agent.docker("update", "--restart=no", service.inspect()["Id"])
        backup_round_trip(service, folder)
    candidates = {}
    compose = agent.Service.compose

    def track(service, *args, **kwargs):
        if "up" in args:
            check(service.restored_from == originals[service.kind].project
                  and service.project != service.restored_from and service.bind == "127.0.0.1"
                  and "--no-start" in args, "Unexpected recovery project")
            candidates[service.kind] = service
        return compose(service, *args, **kwargs)

    with patch.object(agent, "HOME", folder / "replacement"), patch.object(agent.Service, "compose", track):
        agent.HOME.mkdir(mode=0o700)
        try:
            for kind, identity in services.items():
                source = folder / ("restored-" + kind)
                print("Reviewing recovered", kind, flush=True)
                receipt = restore.review(source)[3]
                source.rename(agent.HOME / ("restore-" + kind))
                review = dict(op="plan", action="restore", service=kind, receipt=receipt)
                plan = agent.dispatch(review)
                check(plan["recovery"] and plan["files"] and agent.load(kind) is None,
                      "Unexpected recovery review")
                apply = dict(review, op="apply", ticket=plan["ticket"], until=plan["until"])
                change = agent.dispatch(apply)
                status = next(item for item in change["services"] if item["id"] == kind)
                check(status["staged"] and status["state"] == "Stopped" and status["recovery"],
                      "Recovery did not report a stopped service")
                candidate = agent.load(kind)
                check(agent.load(kind) == candidate and candidate.inspect()["State"]["Status"] == "created",
                      "Recovery activated early")
                try:
                    agent.dispatch(apply)
                except agent.Check as error:
                    check("already exists" in str(error), "Unexpected recovery refusal")
                else:
                    raise RuntimeError("Second restore accepted")
                row = agent.service_status(candidate)
                proposal = agent.dispatch(dict(op="plan", service=kind, action="start"))
                check(row["staged"] and row["recovery"] and proposal["recovery"], "Recovery not identified")
                action(kind, "start")
                check(ready(candidate) == (candidate.container if kind == "guard" else identity),
                      "Restored identity changed")
                check(originals[kind].inspect()["State"]["Status"] == "exited", "Original restarted")
                print(kind, "restored service online, original stopped", flush=True)
            if delivery:
                test_delivery()
        finally:
            for candidate in candidates.values():
                discard(candidate, folder)


def exercise(guard=False, delivery=False, backups=False, updates=False, recovery=False):
    with tempfile.TemporaryDirectory(prefix="vena-lab-") as folder:
        agent.HOME = Path(folder) / "operator"
        reserved = {}
        for kind in agent.PORTS:
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            reserved[kind] = sock
            agent.BIND[kind] = sock.getsockname()[1]
        check(agent.overview()["services"] == [] and not agent.HOME.exists(), "Expected a clean host")
        services = {}
        try:
            for kind in ("smp", "xftp", "guard"):
                if kind == "guard" and not guard:
                    continue
                args = {} if kind == "guard" else {"name": "127.0.0.1"}
                if kind == "xftp":
                    args["quota"] = 1
                try:
                    agent.dispatch(dict(op="plan", service=kind, action="install", **args))
                except agent.Check as error:
                    check(str(error) == "This port is in use.", str(error))
                else:
                    raise RuntimeError("Port conflict missed")
                reserved[kind].close()
                # A digest-only reference and a versioned reference to the same
                # pinned relay exercise the switch without fetching old images.
                pinned = {}
                if updates and kind != "guard":
                    pinned[kind] = agent.IMAGES[kind].split(":")[0] + "@" + agent.IMAGES[kind].split("@")[1]
                with patch.dict(agent.IMAGES, pinned):
                    action(kind, "install", **args)
                s = agent.load(kind)
                services[kind] = ready(s)
                action(kind, "stop")
                check(s.status(s.inspect()) == "Stopped", "Stop failed")
                if backups and not recovery:
                    backup_round_trip(s, Path(folder))
                action(kind, "start")
                check(ready(s) == services[kind], "Identity changed on start")
                action(kind, "restart")
                for other, identity in services.items():
                    check(ready(agent.load(other)) == identity, "Service changed on restart")
                print(kind, "independent restart passed", flush=True)
                if updates:
                    update_round_trip(s, services[kind], Path(folder))
            # Simulate a stale expected port without changing the service, its
            # manifest or any firewall rule. The other checks must still work.
            with patch.dict(agent.BIND, {"smp": 0}):
                checks = {row["id"]: row for row in agent.dispatch({"op":"status"})["services"]}
                check(checks["smp"] == dict(id="smp", state="Unavailable", issue="ports"),
                      "Unexpected service check result")
                for kind in services.keys() - {"smp"}:
                    row = checks[kind]
                    check(row["state"] == ("Responding" if kind == "guard" else "Listening")
                          and row["binding"] == "local" and type(row["restarts"]) is int,
                          "Other services disappeared")
            print("Isolated port mismatch and independent service checks passed", flush=True)
            if delivery:
                test_delivery()
            if recovery:
                cutover(services, Path(folder), delivery)
        finally:
            for sock in reserved.values():
                sock.close()
            for kind in agent.PORTS:
                s = agent.load(kind)
                if s:
                    discard(s, Path(folder))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-guard", action="store_true")
    parser.add_argument("--delivery", action="store_true")
    parser.add_argument("--backups", action="store_true")
    parser.add_argument("--updates", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    exercise(args.include_guard or args.delivery or args.backups or args.updates or args.restore,
             args.delivery, args.backups, args.updates, args.restore)
