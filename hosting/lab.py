# SPDX-License-Identifier: AGPL-3.0-only
"""Opt-in disposable Linux Docker exercise. Never read the operator's manifests."""
import argparse
import contextlib
import http.client
import json
from pathlib import Path
import socket
import tempfile
import time

import agent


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


def exercise(guard=False, delivery=False):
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
                action(kind, "install", **args)
                s = agent.load(kind)
                services[kind] = ready(s)
                action(kind, "stop")
                check(s.status(s.inspect()) == "Stopped", "Stop failed")
                action(kind, "start")
                check(ready(s) == services[kind], "Identity changed on start")
                action(kind, "restart")
                for other, identity in services.items():
                    check(ready(agent.load(other)) == identity, "Service changed on restart")
                print(kind, "independent restart passed", flush=True)
            if delivery:
                test_delivery()
        finally:
            for sock in reserved.values():
                sock.close()
            for kind in agent.PORTS:
                s = agent.load(kind)
                if s:
                    check(s.bind == "127.0.0.1" and agent.HOME.parent == Path(folder), "Unknown service")
                    args = ["down", "--volumes", "--timeout", "20"]
                    if kind == "guard":
                        # This image carries the random per-test project name.
                        args.extend(["--rmi", "local"])
                    s.compose(*args)
                    if kind == "guard" and agent.docker("image", "ls", "-q", s.label + ":local"):
                        agent.docker("image", "rm", s.label + ":local")
                    check(s.inspect() is None and not agent.docker(
                        "volume", "ls", "--filter", "name=^" + s.project + "_", "-q"), "Cleanup failed")
                    print(kind, "disposable project removed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-guard", action="store_true")
    parser.add_argument("--delivery", action="store_true")
    args = parser.parse_args()
    exercise(args.include_guard or args.delivery, args.delivery)
