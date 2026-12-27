# SPDX-License-Identifier: AGPL-3.0-only
"""Review recovered files locally, then prepare fresh stopped storage on a trusted host."""
import argparse
import dataclasses
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import subprocess
import sys
import tarfile
import time

if __package__:
    from . import agent
elif "agent" not in globals():
    # The isolated SSH operator supplies its own reviewed agent module.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import agent

DOCKER = ("/usr/bin/docker", "--host", agent.SOCKET, "cp", "-a")
ENV = {"LANG": "C", "PATH": "/usr/bin:/bin"}


def check(ok):
    agent.require(ok, "Check the recovered files and review code.")


def inventory(stream):
    """One pass, keeping metadata and file digests only. Never extract into a host path."""
    entries = {}
    with tarfile.open(fileobj=stream, mode="r|") as source:
        for item in source:
            name = PurePosixPath(item.name)
            check(not name.is_absolute() and ".." not in name.parts and "\\" not in item.name
                  and str(name) not in entries and item.uid >= 0 and item.gid >= 0
                  and item.type in (tarfile.DIRTYPE, tarfile.REGTYPE, tarfile.AREGTYPE)
                  and not item.issparse() and not item.mode & 0o6000)
            if not name.parts:
                check(item.isdir())
            digest = ""
            if item.isfile():
                digest = hashlib.file_digest(source.extractfile(item), "sha256").hexdigest()
            entries[str(name)] = (item.uid, item.gid, item.mode, item.size, digest)
    return entries


def review(folder):
    check(folder.is_dir() and not folder.is_symlink() and folder.stat().st_uid == os.geteuid()
          and not folder.stat().st_mode & 0o077)
    files = {p.name: p for p in folder.iterdir()}
    configs = [f"{key}.json" for key in agent.PORTS if f"{key}.json" in files]
    check(len(configs) == 1)
    kind = configs[0][:-5]
    check(set(files) == {configs[0], *(k + ".tar" for k in agent.VOLUMES[kind])})
    for path in files.values():
        check(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1
              and path.stat().st_uid == os.geteuid())
    config = files[configs[0]]
    check(config.stat().st_size < 4096)
    settings = json.loads(config.read_bytes())
    check(set(settings) == {"name", "quota", "kind", "project"} and settings["kind"] == kind)
    original = agent.Service(**settings)
    volumes = {}
    for key in agent.VOLUMES[kind]:
        with files[key + ".tar"].open("rb") as stream:
            volumes[key] = inventory(stream)
            check("." in volumes[key])
    needed = ("reviews.sqlite3", "scout_chat.db", "scout_agent.db") if kind == "guard" else (
        "fingerprint", agent.INI[kind])
    identity = volumes["profile" if kind == "guard" else "identity"]
    for name in needed:
        check(name in identity and identity[name][3] > 0 and identity[name][4])
    release = agent.desired(kind)
    summary = [original.storage(), agent.FORMATS[kind], release, volumes]
    receipt = hashlib.sha256(json.dumps(summary, sort_keys=True).encode()).hexdigest()
    return original, release, volumes, receipt


def readback(container, target):
    with subprocess.Popen([*DOCKER, container + ":" + target + "/.", "-"], env=ENV,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            values = inventory(process.stdout)
            while process.stdout.read(65536):
                pass
            check(process.wait(timeout=20) == 0)
            return values
        finally:
            if process.poll() is None:
                process.kill()


def copy_to_volume(path, container, target):
    # Rebuild a plain tar so Docker sees precisely the paths and types reviewed
    # by Python, without inherited extensions or a trailing second archive.
    with path.open("rb") as file, tarfile.open(fileobj=file, mode="r|") as archive, subprocess.Popen(
            [*DOCKER, "-", container + ":" + target], env=ENV,
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            with tarfile.open(fileobj=process.stdin, mode="w|") as out:
                for src in archive:
                    name = PurePosixPath(src.name)
                    check(not name.is_absolute() and ".." not in name.parts and "\\" not in src.name
                          and src.type in (tarfile.DIRTYPE, tarfile.REGTYPE, tarfile.AREGTYPE)
                          and not src.issparse() and not src.mode & 0o6000)
                    entry = tarfile.TarInfo(str(name))
                    entry.mode, entry.uid, entry.gid, entry.mtime = src.mode, src.uid, src.gid, int(src.mtime)
                    entry.type, entry.size = src.type, src.size
                    out.addfile(entry, archive.extractfile(src) if src.isfile() else None)
            process.stdin.close()
            check(process.wait(timeout=120) == 0)
        finally:
            if process.poll() is None:
                process.kill()


def verify_stopped(service, release):
    row = service.inspect()
    check(row and row["State"]["Status"] == "created" and row["State"]["StartedAt"].startswith("0001-")
          and row["HostConfig"]["RestartPolicy"]["Name"] == "no"
          and agent.installed(row) == release and row["Config"]["Labels"].get(agent.LAYOUT) == agent.FORMATS[service.kind])
    agent.check_volumes(service)
    agent.idle_storage(service, row)
    agent.check_original(service)
    return row["Id"]


def remote(request):
    kind = request["service"]
    folder = agent.HOME / ("restore-" + kind)
    agent.require(agent.load(kind) is None, "A service of this type already exists.")
    agent.require(folder.is_dir() and not folder.is_symlink(), "Prepare the recovered folder on this host.")
    original, release, volumes, receipt = review(folder)
    check(original.kind == kind and secrets.compare_digest(receipt, request["receipt"]))
    spec = dict(action="restore", service=kind, name=original.name, quota=original.quota,
                port=agent.BIND[kind], target=agent.version(kind, release), recovery=True,
                files=sum(1 for volume in volumes.values() for item in volume.values() if item[4]))
    # Include the full receipt in the reviewed state, never in the response.
    bound = dict(spec, receipt=receipt)
    now = int(time.time())
    if request["op"] == "plan":
        until = now + 120
        return dict(spec, until=until, ticket=agent.stamp(bound, until))
    until = request["until"]
    agent.require(type(until) is int and now < until <= now + 120
                  and request["ticket"] == agent.stamp(bound, until), "Plan changed. Review again.")
    _stage(folder, original, release, volumes)
    return agent.overview(changed=kind)


def stage(folder, expected):
    original, release, volumes, receipt = review(folder)
    check(expected == receipt)
    return _stage(folder, original, release, volumes)


def _stage(folder, original, release, volumes):
    kind = original.kind
    size = sum(data[3] for volume in volumes.values() for data in volume.values())
    with agent.exclusive():
        agent.require(agent.load(kind) is None, "A service of this type already exists.")
        service = dataclasses.replace(original, project="vena_" + secrets.token_hex(10),
                                      restored_from=original.project)
        agent.check_original(service)
        free = agent.preflight()["free"]
        agent.require(free >= max(service.quota, (size + agent.GIB - 1) // agent.GIB) + 3,
                      "Free more disk space on the host.")
        agent.check_port(service)
        check(service.inspect() is None and not agent.docker(
            "volume", "ls", "--filter", "name=^" + service.project + "_", "-q"))
        args = ["up", "--no-start", "--no-recreate"]
        if kind == "guard":
            args.append("--build")
        try:
            service.compose(*args, timeout=480, reviewed=release)
            service = dataclasses.replace(service, container=verify_stopped(service, release))
            for key, target in agent.VOLUMES[kind].items():
                # Docker cp preserves file owners but ignores the root of an
                # existing volume. Seed that directory from the reviewed image
                # and reject unexpected contents or incompatible permissions.
                empty = readback(service.container, target)
                agent.require(empty == {".": volumes[key]["."]},
                              "Check empty volume ownership and permissions.")
                copy_to_volume(folder / (key + ".tar"), service.container, target)
                verify_stopped(service, release)
                check(readback(service.container, target) == volumes[key])
            verify_stopped(service, release)
            agent.save(service)
        except Exception:
            # Never remove storage after an ambiguous Compose or save result.
            raise agent.Check("Restore interrupted. Check stopped project " + service.project +
                              " and its storage before retrying.") from None
    return service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stage", metavar="REVIEW_CODE")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.stage is None:
            service, image, volumes, receipt = review(args.folder)
            print("Service", service.kind, service.name, agent.version(service.kind, image))
            for key, entries in volumes.items():
                print(key, sum(1 for e in entries.values() if e[4]), "files")
            print("Review code", receipt)
            print("Keep the original offline. Staging creates new stopped storage.")
        else:
            check(re.fullmatch("[0-9a-f]{64}", args.stage))
            service = stage(args.folder, args.stage)
            print("Verified and stopped", service.kind, service.project)
            print("Keep the original offline. Review Start separately in Hosting.")
    except agent.Check as error:
        sys.exit(str(error))
    except Exception:
        sys.exit("Could not read the recovery. Check the trusted files and directory permissions.")


if __name__ == "__main__":
    main()
