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
GIB = 1024**3


class Check(Exception):
    """Only messages written by this program can reach the operator."""


def require(condition, message="Check the request."):
    if not condition:
        raise Check(message)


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

    def __post_init__(self):
        require(self.kind in PORTS and re.fullmatch("vena_[a-f0-9]{20}", self.project))
        require(self.name == domain_name(self.name))
        require(self.kind != "guard" or self.name == "127.0.0.1")
        require(type(self.quota) is int and (1 <= self.quota <= 4096 if self.kind == "xftp"
                                            else self.quota == 0), "Choose a file limit from 1 to 4096 GB.")

    @property
    def bind(self):
        return "127.0.0.1" if self.name == "127.0.0.1" else "0.0.0.0"

    @property
    def label(self):
        return self.project + "-" + self.kind

    def spec(self):
        kind = self.kind
        volumes = VOLUMES[kind]
        entry = {
            "container_name": self.label, "labels": {LABEL: self.label},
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
        return {"services": {kind: entry},
                "volumes": {v: {"labels": {LABEL: self.label}} for v in volumes}}

    def compose(self, *args, timeout=90, reviewed=None):
        spec = self.spec()
        with contextlib.ExitStack() as stack:
            if self.kind == "guard" and "--build" in args:
                clean = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="vena-source-")))
                require(build_hash(clean) == reviewed, "Guard source changed. Review again.")
                spec["services"]["guard"]["build"]["context"] = str(clean)
            return docker("compose", "--env-file", "/dev/null", "--project-name", self.project,
                          "--project-directory", str(SOURCE), "--file", "-", *args,
                          spec=spec, timeout=timeout, error="Compose failed. Refresh this service.")

    def inspect(self):
        found = docker("ps", "-a", "--no-trunc", "--filter", "name=^/" + self.label + "$",
                       "--format", "{{.ID}}")
        if not found:
            return None
        require(re.fullmatch("[0-9a-f]{64}", found), "Check the container name.")
        row = json.loads(docker("inspect", "--type", "container", found))[0]
        labels = row["Config"]["Labels"]
        require(labels.get(LABEL) == self.label and labels.get("com.docker.compose.project") == self.project
                and labels.get("com.docker.compose.service") == self.kind, "Unrecognized container.")
        mounts = {m.get("Name"): m["Destination"] for m in row["Mounts"] if m["Type"] == "volume"}
        require(mounts == {self.project + "_" + v: dest for v, dest in VOLUMES[self.kind].items()},
                "Check service storage.")
        port = f"{PORTS[self.kind]}/tcp"
        require(row["HostConfig"]["PortBindings"] == {
            port: [{"HostIp": self.bind, "HostPort": str(BIND[self.kind])}]}, "Check the port mapping.")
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
    if not path.exists():
        return None
    require(path.is_file() and not path.is_symlink(), "Check the host configuration.")
    service = Service(**json.loads(path.read_text()))
    require(service.kind == kind)
    return service


def save(service):
    dest = HOME / (service.kind + ".json")
    with tempfile.NamedTemporaryFile(dir=HOME, delete=False) as file:
        file.write(json.dumps(dataclasses.asdict(service)).encode())
        file.flush()
        os.fsync(file.fileno())
    try:
        os.link(file.name, dest)
    finally:
        os.unlink(file.name)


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


def overview():
    result = preflight()
    services = []
    for kind in PORTS:
        s = load(kind)
        if s:
            entry = {"id": kind, "name": s.name, "quota": s.quota, "port": BIND[kind],
                     "state": s.status(s.inspect())}
            latest = last_backup(kind)
            if latest:
                entry["backup"] = latest
            services.append(entry)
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


def check_stopped(service, spec):
    row = service.inspect()
    require(row and row["Id"] == spec["container"] and row["State"]["Status"] == "exited"
            and row["State"]["StartedAt"] == spec["started"]
            and row["State"]["FinishedAt"] == spec["finished"], "Service changed. Review again.")
    for volume, target in VOLUMES[service.kind].items():
        require(not any(m["Destination"].startswith(target + "/") for m in row["Mounts"]),
                "Unexpected nested storage.")
        require(not docker("ps", "--filter", "volume=" + service.project + "_" + volume, "-q"),
                "Stop other users of this storage.")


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
        require(service and action in ("start", "restart", "stop", "retry", "backup"))
        row = service.inspect()
        if action == "retry":
            require(row is None, "Refresh Hosting.")
        else:
            require(row is not None, "Refresh Hosting.")
            require((action in ("start", "backup")) == (service.status(row) == "Stopped"), "Refresh Hosting.")
            spec.update(container=row["Id"], started=row["State"]["StartedAt"],
                        status=row["State"]["Status"])
            if action == "backup":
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
        spec.update(ipv4=resolve(service.name), image=IMAGES[kind] if kind in IMAGES else build_hash())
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
        elif action == "backup":
            try:
                backup_tools()["create"](HOME, dataclasses.asdict(s), VOLUMES[kind], spec["container"],
                                          spec["recipient"], lambda: check_stopped(s, spec))
            except Check:
                raise
            except Exception:
                raise Check("Backup failed. Check key, disk space and stopped service.") from None
        else:
            docker(action, spec["container"], timeout=90, error="Check the service and refresh.")
        return overview()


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
