# SPDX-License-Identifier: AGPL-3.0-only
"""Encrypt stopped Docker volumes on the host. Recover offline on a trusted computer."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

VOLUMES = {"guard": ("profile",), "smp": ("identity", "state"), "xftp": ("identity", "state", "files")}
GPG = ("/usr/bin/gpg", "--no-options", "--batch", "--no-tty", "--no-auto-key-retrieve")
ENV = {"LANG": "C", "PATH": "/usr/bin:/bin"}


class InvalidBackup(Exception):
    pass


def check(ok):
    if not ok:
        raise InvalidBackup()


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


@contextlib.contextmanager
def recipient(home):
    """Use one reviewed public certificate in an isolated, short-lived keyring."""
    source = home / "backup-recipient.asc"
    check(not source.is_symlink() and source.is_file() and source.stat().st_size <= 256 * 1024)
    blob = source.read_bytes()
    check(blob.startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----")
          and blob.count(b"-----BEGIN PGP ") == 1 and blob.rstrip().endswith(b"-----END PGP PUBLIC KEY BLOCK-----"))
    with tempfile.TemporaryDirectory(prefix="vena-pub-") as folder:
        pub = Path(folder) / "recipient.asc"
        pub.write_bytes(blob)
        cmd = [*GPG, "--no-autostart", "--homedir", folder]
        listing = subprocess.run([*cmd, "--with-colons", "--show-keys", str(pub)], env=ENV,
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
        fields = [line.split(":") for line in listing.stdout.decode().splitlines()]
        keys = [row for row in fields if row[0] in ("pub", "sec", "ssb")]
        check(len(keys) == 1 and keys[0][0] == "pub" and keys[0][1] not in ("r", "e", "d")
              and "E" in keys[0][11])
        fingerprint = next(row[9] for row in fields if row[0] == "fpr")
        check(re.fullmatch("[0-9A-F]{40}|[0-9A-F]{64}", fingerprint))
        yield fingerprint, [*cmd, "--compress-algo", "none", "--recipient-file", str(pub), "--encrypt"]


def fingerprint(home):
    with recipient(home) as (key, _):
        return key


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def copy_volume(container, target, command, path, deadline):
    """Pipe Docker's tar stream to GPG. No plaintext service files on the host filesystem."""
    args = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "cp", "-a",
            container + ":" + target + "/.", "-"]
    # Keep a reserve for the running services. The operator is a single-threaded
    # Linux process. Limit only the GPG child, never the host or Docker daemon.
    available = shutil.disk_usage(path.parent).free - 512 * 1024**2
    check(available > 0 and deadline > time.monotonic())

    def limit_output():
        import resource
        _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        cap = available if hard == resource.RLIM_INFINITY else min(available, hard)
        resource.setrlimit(resource.RLIMIT_FSIZE, (cap, hard))

    with path.open("xb") as dest, subprocess.Popen(
            args, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as cp:
        try:
            subprocess.run(command, env=ENV, stdin=cp.stdout, stdout=dest, stderr=subprocess.DEVNULL,
                           preexec_fn=limit_output, check=True, timeout=max(1, deadline - time.monotonic()))
            check(cp.wait(timeout=10) == 0 and dest.tell() > 0)
            dest.flush()
            os.fsync(dest.fileno())
        finally:
            if cp.poll() is None:
                cp.kill()


def create(home, service, volumes, container, expected, check_stopped):
    kind = service["kind"]
    check(set(volumes) == set(VOLUMES[kind]))
    backups = home / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    check(not backups.is_symlink() and backups.stat().st_uid == os.geteuid() and not backups.stat().st_mode & 0o077)
    tag = kind + "-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(5)
    deadline = time.monotonic() + 450
    with recipient(home) as (key, command):
        check(key == expected)
        stage = Path(tempfile.mkdtemp(prefix=".partial-", dir=backups))
        try:
            hashes = {}
            for name, target in volumes.items():
                check_stopped()
                archive = stage / (name + ".tar.gpg")
                copy_volume(container, target, command, archive, deadline)
                hashes[name] = digest(archive)
            metadata = dict(format=1, service=service, recipient=key, volumes=hashes, backup=tag)
            with (stage / "manifest.gpg").open("xb") as out:
                subprocess.run(command, env=ENV, input=json.dumps(metadata).encode("ascii"),
                               stdout=out, stderr=subprocess.DEVNULL, timeout=15, check=True)
                out.flush()
                os.fsync(out.fileno())
            check_stopped()
            sync(stage)
            stage.rename(backups / tag)
            sync(backups)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return tag


def check_tar(path):
    """Allow directories and ordinary files only. Do not materialize untrusted paths."""
    with tarfile.open(path, "r|") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            check(not name.is_absolute() and ".." not in name.parts and "\\" not in member.name)
            check(member.isdir() or (member.isfile() and name.parts and not member.issparse()))


def recover(source, destination, keyring=None):
    """Recover into a new private directory only. This path never calls Docker or starts chat."""
    check(source.is_dir() and not source.is_symlink())
    manifest = source / "manifest.gpg"
    check(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size < 65536)
    args = [*GPG]
    if keyring:
        args.extend(["--homedir", str(keyring)])
    args.extend(["--decrypt", "--"])
    result = subprocess.run([*args, str(manifest)], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=120, check=True)
    meta = json.loads(result.stdout)
    kind = meta["service"]["kind"]
    check(meta["format"] == 1 and kind in VOLUMES and set(meta["volumes"]) == set(VOLUMES[kind]))
    check(meta["backup"] == source.name and re.fullmatch(kind + r"-\d{8}T\d{6}Z-[0-9a-f]{10}", source.name))
    check(re.fullmatch(r"vena_[0-9a-f]{20}", meta["service"]["project"]))
    for name in VOLUMES[kind]:
        src = source / (name + ".tar.gpg")
        check(src.is_file() and not src.is_symlink() and digest(src) == meta["volumes"][name])
    destination.mkdir(mode=0o700)
    try:
        for name in VOLUMES[kind]:
            src = source / (name + ".tar.gpg")
            path = destination / (name + ".tar")
            with path.open("xb") as out, src.open("rb") as encrypted:
                subprocess.run(args[:-1], stdin=encrypted, stdout=out, stderr=subprocess.DEVNULL, check=True)
                out.flush()
                os.fsync(out.fileno())
            check_tar(path)
        config = destination / (kind + ".json")
        config.write_text(json.dumps(meta["service"]), encoding="ascii")
        sync(config)
        sync(destination)
    except BaseException:
        shutil.rmtree(destination)
        raise
    return kind


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recover a trusted Vena backup offline. Use a new private directory.")
    parser.add_argument("backup", type=Path)
    parser.add_argument("destination", type=Path)
    options = parser.parse_args()
    os.umask(0o077)
    try:
        kind = recover(options.backup, options.destination)
    except FileExistsError:
        sys.exit("Choose a new destination.")
    except Exception:
        sys.exit("Recovery failed. Check the backup, private key, available space and destination.")
    print("Recovered", kind, "offline. Check the files before restoring a stopped service.")
