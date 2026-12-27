# SPDX-License-Identifier: AGPL-3.0-only
"""Vena operator command. One JSON request per SSH session. No network listener."""
import contextlib
import dataclasses
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1]
HOME = Path.home() / ".local" / "share" / "vena-host"
SOCKET = "unix:///var/run/docker.sock"
PORTS = {"smp": 5223, "xftp": 443, "guard": 18473}
BIND = dict(PORTS)
IMAGES = {
    "smp": "simplexchat/smp-server:v7.2.1@sha256:a2b810dc45ebc72eb697fb79f56b89ae7371fc111b7dcc6cdb46d2165edb143c",
    "xftp": "simplexchat/xftp-server:v7.2.1@sha256:886847ec4ff863b43cd32f9c02a0df15829b479f6ec4a0cf184014ef30b50d3c",
}
VOLUMES = {
    "smp": {"identity": "/etc/opt/simplex", "state": "/var/opt/simplex"},
    "xftp": {"identity": "/etc/opt/simplex-xftp", "state": "/var/opt/simplex-xftp", "files": "/srv/xftp"},
    "guard": {"profile": "/data"},
}
INI = {"smp": "smp-server.ini", "xftp": "file-server.ini"}
LABEL = "org.vena.service"
RELEASE = "org.vena.release"
LAYOUT = "org.vena.storage"
# Change a storage label before shipping a release that cannot safely read
# data written by its predecessor in both directions.
FORMATS = {"guard": "guard-v1", "smp": "smp-7.2.1", "xftp": "xftp-7.2.1"}
GIB = 1024**3


class Check(Exception):
    """Only messages written by this program can reach the operator."""

    def __init__(self, message, issue="inspect"):
        super().__init__(message)
        self.issue = issue


def require(condition, message="Check the request.", issue="inspect"):
    if not condition:
        raise Check(message, issue)


def docker(*args, spec=None, timeout=10, error="Check Docker access."):
    env = dict(PATH="/usr/bin:/bin", HOME=str(Path.home()), LANG="C.UTF-8")
    cmd = ["/usr/bin/docker", "--host", SOCKET, *args]
    try:
        p = subprocess.run(cmd, input=json.dumps(spec).encode() if spec else b"",
                           cwd=SOURCE, env=env, capture_output=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        raise Check(error) from None
    require(p.returncode == 0, error)
    return p.stdout.decode().strip()


def preflight():
    require(sys.platform == "linux" and platform.machine() == "x86_64",
            "Use an x86-64 Linux server.")
    major = docker("version", "--format", "{{.Server.Version}}").split(".")[0]
    require(major.isdecimal() and int(major) >= 28, "Use Docker Engine 28 or newer.")
    version = docker("compose", "version", "--short", error="Install Docker Compose.")
    require(re.match(r"^v?[2-9]\.", version), "Update Docker Compose.")
    path = docker("info", "--format", "{{.DockerRootDir}}")
    try:
        space = shutil.disk_usage(path)
    except OSError:
        raise Check("Check free space on the Docker drive.") from None
    return {"free": space.free // GIB, "total": space.total // GIB}


def domain_name(value):
    require(type(value) is str and 1 <= len(value) <= 253, "Enter a hostname.")
    if value == "127.0.0.1":
        return value
    parts = value.lower().split(".")
    require(len(parts) >= 2 and parts[-1].isalpha() and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p) for p in parts),
        "Enter a DNS name or 127.0.0.1 for local testing.")
    return value.lower()


def resolve(name):
    if name == "127.0.0.1":
        return name
    try:
        ips = {ipaddress.ip_address(row[4][0]) for row in socket.getaddrinfo(
            name, None, socket.AF_INET, socket.SOCK_STREAM)}
    except OSError:
        raise Check("Check the hostname's IPv4 record.") from None
    require(len(ips) == 1 and next(iter(ips)).is_global,
            "Use a hostname with one public IPv4 record.")
    return str(next(iter(ips)))


@dataclasses.dataclass(frozen=True)
class Service:
    kind: str
    name: str
    quota: int
    project: str
    # The original project always owns the volumes. Each replacement gets
    # its own Compose project and remains stopped until a separate Start.
    deployment: str = ""
    container: str = ""
    previous: str = ""
    previous_id: str = ""
    restored_from: str = ""

    def __post_init__(self):
        require(self.kind in PORTS and re.fullmatch("vena_[a-f0-9]{20}", self.project))
        for name in (self.deployment, self.previous):
            require(name == "" or re.fullmatch("vena_[a-f0-9]{20}", name))
        for value in (self.container, self.previous_id):
            require(value == "" or re.fullmatch("[a-f0-9]{64}", value))
        require(bool(self.previous) == bool(self.previous_id) and self.previous != self.instance)
        require(not self.restored_from or (re.fullmatch("vena_[a-f0-9]{20}", self.restored_from)
                                            and self.restored_from != self.project))
        require(self.name == domain_name(self.name))
        require(self.kind != "guard" or self.name == "127.0.0.1")
        require(type(self.quota) is int and (1 <= self.quota <= 4096 if self.kind == "xftp"
                                            else self.quota == 0), "Choose a file limit from 1 to 4096 GB.")

    @property
    def bind(self):
        return "127.0.0.1" if self.name == "127.0.0.1" else "0.0.0.0"

    @property
    def instance(self):
        return self.deployment or self.project

    @property
    def label(self):
        return self.instance + "-" + self.kind

    def alternate(self):
        require(self.previous and self.container, "No previous version is available.")
        return dataclasses.replace(self, deployment=self.previous, container=self.previous_id,
                                   previous=self.instance, previous_id=self.container)

    def storage(self):
        # Recovery takes place on a different host with new container IDs.
        return {"kind": self.kind, "name": self.name, "quota": self.quota, "project": self.project}

    def spec(self):
        kind = self.kind
        volumes = VOLUMES[kind]
        entry = {
            "container_name": self.label, "labels": {LABEL: self.label, LAYOUT: FORMATS[kind]},
            "restart": "unless-stopped", "stop_grace_period": "60s",
            "ports": [f"{self.bind}:{BIND[kind]}:{PORTS[kind]}"],
            "volumes": [f"{v}:{target}" for v, target in volumes.items()],
            "security_opt": ["no-new-privileges:true"], "logging": {"driver": "none"},
        }
        if kind == "guard":
            entry.update(image=self.label + ":local", build={"context": str(SOURCE)},
                         read_only=True, init=True, cap_drop=["ALL"], tmpfs=["/tmp:mode=1777,nosuid,nodev"])
        else:
            env = {"ADDR": self.name}
            if kind == "smp":
                env["WEB_MANUAL"] = "1"
            else:
                env["QUOTA"] = f"{self.quota}gb"
            # No password in the Compose manifest or Docker logs. Refuse to
            # start an existing server if its access restriction was lost.
            ini = volumes["identity"] + "/" + INI[kind]
            init = (f'if [ -e "{ini}" ]; then grep -Eq "^create_password = [a-f0-9]{{48}}$$" "{ini}"; '
                    'else PASS=$$(openssl rand -hex 24); test -n "$$PASS"; export PASS; fi; '
                    'exec /usr/local/bin/entrypoint')
            entry.update(image=IMAGES[kind], environment=env,
                         entrypoint=["/bin/sh", "-ec", init])
        definitions = {v: {"labels": {LABEL: self.label}} for v in volumes}
        if self.instance != self.project:
            definitions = {v: {"external": True, "name": self.project + "_" + v} for v in volumes}
            entry["volumes"] = [dict(type="volume", source=v, target=dest, volume={"nocopy": True})
                                for v, dest in volumes.items()]
        if self.instance != self.project or self.restored_from:
            entry["restart"] = "no"
        return {"services": {kind: entry}, "volumes": definitions}

    def compose(self, *args, timeout=90, reviewed=None):
        spec = self.spec()
        if reviewed:
            spec["services"][self.kind]["labels"][RELEASE] = reviewed
        with contextlib.ExitStack() as stack:
            if self.kind == "guard" and "--build" in args:
                clean = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="vena-source-")))
                require(build_hash(clean) == reviewed, "Guard source changed. Review again.")
                spec["services"]["guard"]["build"]["context"] = str(clean)
            return docker("compose", "--env-file", "/dev/null", "--project-name", self.instance,
                          "--project-directory", str(SOURCE), "--file", "-", *args,
                          spec=spec, timeout=timeout, error="Compose failed. Refresh this service.")

    def inspect(self):
        found = docker("ps", "-a", "--no-trunc", "--filter", "name=^/" + self.label + "$",
                       "--format", "{{.ID}}")
        if not found:
            require(not self.container, "Selected container missing. Check the host.", "missing")
            return None
        require(re.fullmatch("[0-9a-f]{64}", found), "Check the container name.")
        require(not self.container or self.container == found, "Container changed. Check the host.", "identity")
        row = json.loads(docker("inspect", "--type", "container", found))[0]
        labels = row["Config"]["Labels"]
        require(labels.get(LABEL) == self.label and labels.get("com.docker.compose.project") == self.instance
                and labels.get("com.docker.compose.service") == self.kind, "Unrecognized container.", "identity")
        mounts = {m.get("Name"): m["Destination"] for m in row["Mounts"] if m["Type"] == "volume"}
        require(mounts == {self.project + "_" + v: dest for v, dest in VOLUMES[self.kind].items()},
                "Check service storage.", "storage")
        port = f"{PORTS[self.kind]}/tcp"
        require(row["HostConfig"]["PortBindings"] == {
            port: [{"HostIp": self.bind, "HostPort": str(BIND[self.kind])}]}, "Check the port mapping.", "ports")
        return row

    def status(self, row):
        if row is None:
            return "Incomplete"
        state = row["State"]
        if state["Status"] in ("exited", "created"):
            return "Stopped"
        if state["Status"] != "running":
            return "Check service"
        if self.kind == "guard":
            return {"healthy": "Responding", "starting": "Starting"}.get(
                state.get("Health", {}).get("Status"), "Check Guard")
        try:
            with socket.create_connection(("127.0.0.1", BIND[self.kind]), timeout=1):
                return "Listening"
        except OSError:
            return "Starting"

    def address(self):
        require(self.kind in INI)
        row = self.inspect()
        require(self.status(row) == "Listening", "Start this server first.")
        folder = VOLUMES[self.kind]["identity"]
        fp = docker("exec", row["Id"], "cat", folder + "/fingerprint")
        line = docker("exec", row["Id"], "grep", "^create_password = ", folder + "/" + INI[self.kind])
        require(re.fullmatch(r"[A-Za-z0-9_-]{43}=", fp)
                and re.fullmatch("create_password = [a-f0-9]{48}", line),
                "Check the server identity and password.")
        extra = "" if PORTS[self.kind] == BIND[self.kind] else ":" + str(BIND[self.kind])
        return f"{self.kind}://{fp}:{line.split()[-1]}@{self.name}{extra}"


def load(kind):
    path = HOME / (kind + ".json")
    require(not path.is_symlink(), "Check the host configuration.")
    if not path.exists():
        return None
    require(path.is_file(), "Check the host configuration.")
    service = Service(**json.loads(path.read_text()))
    require(service.kind == kind)
    return service


def save(service, replacing=None):
    dest = HOME / (service.kind + ".json")
    with tempfile.NamedTemporaryFile(dir=HOME, delete=False) as file:
        file.write(json.dumps(dataclasses.asdict(service)).encode())
        file.flush()
        os.fsync(file.fileno())
    try:
        if replacing:
            require(load(service.kind) == replacing, "Service changed. Review again.")
            os.replace(file.name, dest)
        else:
            os.link(file.name, dest)
        directory = os.open(HOME, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(file.name).unlink(missing_ok=True)


@contextlib.contextmanager
def exclusive():
    import fcntl
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not HOME.is_symlink() and HOME.stat().st_uid == os.geteuid()
            and HOME.stat().st_mode & 0o077 == 0, "Make the Vena host directory private.")
    with (HOME / "lock").open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Check("Another change is running. Check again shortly.") from None
        yield


def last_backup(kind):
    backups = HOME / "backups"
    if not backups.is_dir() or backups.is_symlink():
        return ""
    return max((p.name for p in backups.glob(kind + "-*")
                if re.fullmatch(kind + r"-\d{8}T\d{6}Z-[a-f0-9]{10}", p.name)
                and p.is_dir() and not p.is_symlink() and (p / "manifest.gpg").is_file()), default="")


def service_status(service):
    kind = service.kind
    row = service.inspect()
    entry = {"id": kind, "name": service.name, "quota": service.quota, "port": BIND[kind],
             "state": service.status(row)}
    if row:
        state = row["State"]
        entry["version"] = version(kind, installed(row))
        if service.restored_from and not service.previous and state["Status"] == "created":
            entry["recovery"] = True
        entry["staged"] = bool((service.previous or service.restored_from) and state["Status"] == "created")
        # No Docker error strings, commands, health output, paths or logs on the wire.
        entry["binding"] = "local" if service.bind == "127.0.0.1" else "all"
        restarts = row.get("RestartCount")
        if type(restarts) is int and 0 <= restarts <= 2147483647:
            entry["restarts"] = restarts
        if state.get("OOMKilled") is True:
            entry["issue"] = "memory"
        elif state["Status"] in ("paused", "restarting", "dead"):
            entry["issue"] = state["Status"]
        elif entry["state"] == "Check Guard":
            entry["issue"] = "health"
        elif entry["state"] == "Starting" and kind != "guard":
            entry["issue"] = "listener"
        if service.previous:
            try:
                old = service.alternate().inspect()
                entry["rollback"] = can_return(row, old)
            except Check:
                entry["rollback"] = False
        if not entry["staged"]:
            try:
                entry["update"] = installed(row) != desired(kind)
            except (Check, OSError):
                entry["update"] = False
    latest = last_backup(kind)
    if latest:
        entry["backup"] = latest
    return entry


def overview(changed=None):
    result = preflight()
    services = []
    for kind in PORTS:
        service = None
        try:
            service = load(kind)
            if service:
                services.append(service_status(service))
        except (Check, OSError, ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
            # One bad service must not hide the others. An apply still fails if
            # the selected service itself cannot be verified after the change.
            if changed == kind:
                raise Check("Could not verify the change. Refresh Hosting.") from None
            issue = exc.issue if isinstance(exc, Check) else "inspect"
            services.append(dict(id=kind, state="Unavailable", issue=issue if service else "manifest"))
    return dict(result, services=services)


def build_hash(target=None):
    # Guard's explicit source manifest also covers every Docker build input.
    from runpy import run_path
    digest = hashlib.sha256()
    for name in run_path(str(SOURCE / "tools" / "build_release.py"))["FILES"]:
        path = SOURCE / name
        require(path.resolve() == path and path.is_file(), "Check the Guard source files.")
        contents = path.read_bytes()
        digest.update(name.encode() + b"\0" + hashlib.sha256(contents).digest())
        if target:
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes(contents)
    return digest.hexdigest()


def check_port(service):
    with socket.socket() as sock:
        try:
            sock.bind((service.bind, BIND[service.kind]))
        except PermissionError:
            # The daemon can publish 443 even when the operator cannot bind it.
            p = f"{BIND[service.kind]:04X}"
            for table in ("/proc/net/tcp", "/proc/net/tcp6"):
                if Path(table).exists():
                    require(not any(l.split()[1].endswith(":" + p) and l.split()[3] == "0A"
                                    for l in Path(table).read_text().splitlines()[1:]),
                            "This port is in use.")
        except OSError:
            raise Check("This port is in use.") from None


def backup_tools():
    # The operator runs with -I. Load only the reviewed sibling, never sys.path.
    from runpy import run_path
    path = SOURCE / "hosting" / "backup.py"
    require(path.is_file() and path.resolve() == path, "Check the Vena backup tool.")
    return run_path(str(path))


def restore_request(request):
    # This restricted command never accepts an upload, filename or key. The
    # operator opts in locally by placing a private directory in a fixed slot.
    from runpy import run_path
    fields = {"op", "service", "action", "receipt"}
    if request["op"] == "apply":
        fields.update(("until", "ticket"))
    require(request.keys() == fields and isinstance(request["receipt"], str)
            and re.fullmatch("[0-9a-f]{64}", request["receipt"]), "Check the review code.")
    require(HOME.is_dir() and HOME.resolve() == HOME and HOME.stat().st_uid == os.geteuid()
            and not HOME.stat().st_mode & 0o077, "Prepare private recovery storage first.")
    path = SOURCE / "hosting" / "restore.py"
    require(path.is_file() and path.resolve() == path, "Check the Vena recovery tool.")
    tools = run_path(str(path), init_globals={"agent": sys.modules[__name__]})
    return tools["remote"](request)


def check_stopped(service, spec):
    row = service.inspect()
    require(row and row["Id"] == spec["container"] and row["State"]["Status"] == "exited"
            and row["State"]["StartedAt"] == spec["started"]
            and row["State"]["FinishedAt"] == spec["finished"], "Service changed. Review again.")
    idle_storage(service, row)


def idle_storage(service, row):
    require(row["State"]["Status"] in ("created", "exited"), "Stop this service first.")
    for volume, target in VOLUMES[service.kind].items():
        require(not any(m["Destination"].startswith(target + "/") for m in row["Mounts"]),
                "Unexpected nested storage.")
        require(not docker("ps", "--filter", "volume=" + service.project + "_" + volume, "-q"),
                "Stop other users of this storage.")


def check_original(service):
    # This checks only the local daemon. A remote source must be retired by
    # its operator before activation on a replacement host.
    if service.restored_from:
        for key in VOLUMES[service.kind]:
            require(not docker("ps", "--filter", "volume=" + service.restored_from + "_" + key, "-q"),
                    "Stop the original service first.")


def desired(kind):
    return IMAGES[kind] if kind in IMAGES else build_hash()


def installed(row):
    config = row["Config"]
    return config["Labels"].get(RELEASE, config["Image"])


def version(kind, release):
    if kind == "guard":
        return "Source " + release[:12] if re.fullmatch("[0-9a-f]{64}", release) else "Earlier build"
    match = re.fullmatch(r"simplexchat/[a-z-]+:v([0-9.]{1,18})@sha256:([0-9a-f]{64})", release)
    return "v" + match[1] + " / " + match[2][:12] if match else "Earlier build"


def can_return(row, old):
    if (old["State"]["Status"] not in ("created", "exited")
            or old["HostConfig"]["RestartPolicy"]["Name"] != "no"):
        return False
    # Before activation the candidate has never written to the volumes.
    if row["State"]["Status"] == "created" and row["State"]["StartedAt"].startswith("0001-"):
        return True
    layout = row["Config"]["Labels"].get(LAYOUT)
    return bool(layout and layout == old["Config"]["Labels"].get(LAYOUT))


def check_volumes(service):
    for key in VOLUMES[service.kind]:
        name = service.project + "_" + key
        volume = json.loads(docker("volume", "inspect", name))[0]
        labels = volume.get("Labels") or {}
        require(volume["Name"] == name and labels.get(LABEL) == service.project + "-" + service.kind
                and labels.get("com.docker.compose.project") == service.project
                and labels.get("com.docker.compose.volume") == key, "Check the storage owner.")


def maintenance_plan(service, row, spec, space):
    kind = service.kind
    check_volumes(service)
    idle_storage(service, row)
    spec.update(current=version(kind, installed(row)), source=row["Image"],
                finished=row["State"]["FinishedAt"], deployment=service.instance,
                backup=last_backup(kind), previous=service.previous_id)
    if spec["action"] == "update":
        require(row["State"]["Status"] == "exited", "Start or roll back the prepared version first.")
        require(space["free"] >= (3 if kind == "guard" else 2), "Free more space for the new version.")
        image = desired(kind)
        require(installed(row) != image, "This build is already installed.")
        spec.update(image=image, layout=FORMATS[kind],
                    compatible=row["Config"]["Labels"].get(LAYOUT) == FORMATS[kind])
    else:
        old = service.alternate().inspect()
        require(can_return(row, old), "Storage changed. Review recovery options on the host.")
        spec.update(image=installed(old), oldImage=old["Image"], oldState=old["State"]["Status"],
                    oldStarted=old["State"]["StartedAt"], oldFinished=old["State"]["FinishedAt"])
    spec.update(target=version(kind, spec["image"]))


def switch_version(service, spec):
    kind = service.kind
    candidate = service.alternate() if spec["action"] == "rollback" else None
    if candidate is None:
        candidate = dataclasses.replace(service, deployment="vena_" + secrets.token_hex(10),
                                        container="", previous=service.instance, previous_id=spec["container"])
        require(candidate.instance != service.project and candidate.inspect() is None)
        args = ["up", "--no-start", "--no-recreate"]
        if kind == "guard":
            args.append("--build")
        candidate.compose(*args, timeout=430, reviewed=spec["image"])
        row = candidate.inspect()
        require(row and row["State"]["Status"] == "created" and installed(row) == spec["image"]
                and row["Config"]["Labels"].get(LAYOUT) == spec["layout"], "Check the prepared version.")
        candidate = dataclasses.replace(candidate, container=row["Id"])
    # A build may take minutes. Check the full reviewed state again before
    # parking the old container. No automatic restart or volume replacement.
    current = service.inspect()
    require(current and current["Id"] == spec["container"] and current["Image"] == spec["source"]
            and current["State"]["Status"] == spec["status"]
            and current["State"]["StartedAt"] == spec["started"]
            and current["State"]["FinishedAt"] == spec["finished"], "Service changed. Review again.")
    check_volumes(service)
    idle_storage(service, current)
    row = candidate.inspect()
    require(row and row["HostConfig"]["RestartPolicy"]["Name"] == "no", "Check restart settings.")
    if spec["action"] == "rollback":
        require(can_return(current, row) and row["Image"] == spec["oldImage"]
                and row["State"]["Status"] == spec["oldState"]
                and row["State"]["StartedAt"] == spec["oldStarted"]
                and row["State"]["FinishedAt"] == spec["oldFinished"], "Rollback changed. Review again.")
    else:
        require(row["State"]["Status"] == "created", "Prepared version changed.")
    docker("update", "--restart=no", spec["container"])
    parked = service.inspect()
    require(parked and parked["Id"] == spec["container"] and parked["HostConfig"]["RestartPolicy"]["Name"] == "no"
            and parked["State"]["Status"] == spec["status"], "Check the previous version.")
    idle_storage(candidate, row)
    save(candidate, replacing=service)


def plan(request):
    kind = request["service"]
    action = request.get("action")
    service = load(kind)
    space = preflight()
    spec = {"action": action, "service": kind, "port": BIND[kind]}
    if action == "install":
        require(service is None, "This service already has storage. Refresh Hosting.")
        service = Service(kind, request.get("name", "127.0.0.1"), request.get("quota", 0),
                          "vena_" + "0"*20)
    else:
        require(service and action in ("start", "restart", "stop", "retry", "backup", "update", "rollback"))
        row = service.inspect()
        if action == "retry":
            require(row is None and not service.deployment, "Refresh Hosting.")
        else:
            require(row is not None, "Refresh Hosting.")
            stopped = action in ("start", "backup", "update", "rollback")
            require(stopped == (service.status(row) == "Stopped"), "Refresh Hosting.")
            spec.update(container=row["Id"], started=row["State"]["StartedAt"],
                        status=row["State"]["Status"])
            if action in ("update", "rollback"):
                require(not (service.restored_from and not service.previous and spec["status"] == "created"),
                        "Check the restored service before updating.")
                maintenance_plan(service, row, spec, space)
            elif action == "start":
                idle_storage(service, row)
                check_original(service)
                if service.restored_from and not service.previous and spec["status"] == "created":
                    check_volumes(service)
                    require(row["HostConfig"]["RestartPolicy"]["Name"] == "no" and service.container
                            and row["Config"]["Labels"].get(LAYOUT) == FORMATS[kind],
                            "Check the restored service.")
                    spec.update(recovery=True, staged=True, target=version(kind, installed(row)))
                if service.previous:
                    check_volumes(service)
                    old = service.alternate().inspect()
                    require(old["HostConfig"]["RestartPolicy"]["Name"] == "no"
                            and old["State"]["Status"] in ("created", "exited"), "Check the previous version.")
                    spec.update(deployment=service.instance, previous=old["Id"],
                                target=version(kind, installed(row)), staged=spec["status"] == "created",
                                compatible=bool(row["Config"]["Labels"].get(LAYOUT)
                                                and row["Config"]["Labels"][LAYOUT] == old["Config"]["Labels"].get(LAYOUT)))
            elif action == "backup":
                require(spec["status"] == "exited", "Run this service before backing it up.")
                spec["finished"] = row["State"]["FinishedAt"]
                spec["previous"] = last_backup(kind)
                check_stopped(service, spec)
                try:
                    spec["recipient"] = backup_tools()["fingerprint"](HOME)
                except Exception:
                    raise Check("Check GnuPG and backup-recipient.asc on this host.") from None
        spec["project"] = service.project
    if action in ("install", "retry"):
        require(service.quota + (3 if kind == "guard" else 2) <= space["free"],
                "Free more disk space or lower the quota.")
        spec.update(ipv4=resolve(service.name), image=desired(kind))
        check_port(service)
        service.compose("config", "--quiet")
    spec.update(name=service.name, quota=service.quota)
    return spec


def stamp(spec, until):
    return hashlib.sha256(json.dumps([spec, until], sort_keys=True).encode()).hexdigest()


def dispatch(request):
    require(isinstance(request, dict))
    if request == {"op": "status"}:
        return overview()
    kind = request.get("service")
    require(isinstance(kind, str) and kind in PORTS)
    op = request.get("op")
    if op == "address":
        require(request.keys() == {"op", "service"} and kind != "guard")
        s = load(kind)
        require(s, "Install this server first.")
        return {"address": s.address()}
    require(op in ("plan", "apply"))
    if request.get("action") == "restore":
        return restore_request(request)
    fields = {"op", "service", "action"}
    if request.get("action") == "install" and kind != "guard":
        fields.add("name")
        if kind == "xftp":
            fields.add("quota")
    if op == "plan":
        require(request.keys() == fields)
        spec = plan(request)
        until = int(time.time()) + 120
        return dict(spec, ticket=stamp(spec, until), until=until)
    require(request.keys() == fields | {"ticket", "until"})
    with exclusive():
        spec = plan(request)
        until = request["until"]
        require(type(until) is int and time.time() < until <= int(time.time()) + 120
                and request["ticket"] == stamp(spec, until), "Plan changed. Review again.")
        s = load(kind)
        if not s:
            s = Service(kind, spec["name"], spec["quota"], "vena_" + secrets.token_hex(10))
            save(s)
        action = spec["action"]
        if action in ("install", "retry"):
            # Never reinitialize over missing or partial identity volumes.
            existing = docker("volume", "ls", "--filter", "name=^" + s.project + "_", "-q")
            require(not existing, "Storage already exists. Check the original service.")
            args = ["up", "-d", "--no-recreate"]
            if kind == "guard":
                args.append("--build")
            s.compose(*args, timeout=480, reviewed=spec["image"])
        elif action in ("update", "rollback"):
            switch_version(s, spec)
        elif action == "backup":
            try:
                backup_tools()["create"](HOME, s.storage(), VOLUMES[kind], spec["container"],
                                          spec["recipient"], lambda: check_stopped(s, spec))
            except Check:
                raise
            except Exception:
                raise Check("Backup failed. Check key, disk space and stopped service.") from None
        else:
            docker(action, spec["container"], timeout=90, error="Check the service and refresh.")
            if action == "start" and (s.previous or s.restored_from):
                require(s.inspect()["State"]["Status"] == "running", "Check the selected service.")
                docker("update", "--restart=unless-stopped", spec["container"])
        return overview(changed=kind)


def main():
    os.umask(0o077)
    try:
        line = sys.stdin.buffer.readline(2049)
        require(len(line) <= 2048)
        result = dict(ok=True, **dispatch(json.loads(line)))
    except Check as e:
        result = dict(ok=False, error=str(e))
    except Exception:
        result = dict(ok=False, error="Check the Vena host configuration.")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
