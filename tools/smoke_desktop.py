# SPDX-License-Identifier: AGPL-3.0-only
"""Open a trusted local build in a temporary profile, without connecting to SimpleX."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request
from zipfile import ZipFile


def unpack(archive, folder):
    expected = archive.with_name(archive.name + ".sha256").read_text("ascii").split()[0]
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Desktop archive checksum mismatch")
    if sys.platform == "darwin":
        subprocess.run(["ditto", "-x", "-k", archive, folder], check=True)
        return folder / "Vena.app/Contents/MacOS/Vena"
    if sys.platform == "win32":
        with ZipFile(archive) as package:
            package.extractall(folder)
        return folder / "Vena/Vena.exe"
    with tarfile.open(archive) as package:
        package.extractall(folder, filter="data")
    return folder / "Vena/Vena"


def check(exe, work):
    profile = work / "private"
    env = dict(os.environ, ROOK_DATA_DIR=str(profile), HOME=str(work), LOCALAPPDATA=str(work),
               XDG_CACHE_HOME=str(work / "cache"))
    env.pop("ROOK_CONTAINER", None)
    env.pop("SIMPLEX_LIBS_DIR", None)
    subprocess.run([exe, "--check-runtime"], cwd=work, env=env, check=True, timeout=60)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    opener = build_opener(ProxyHandler({}))
    process = subprocess.Popen([exe, "--headless", "--demo-only", "--port", str(port)],
                               cwd=work, env=env)
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("Vena exited before serving its demo")
            try:
                with opener.open(url + "/api/state", timeout=2) as response:
                    state = json.load(response)
                break
            except URLError:
                time.sleep(0.25)
        else:
            raise TimeoutError("Vena did not start")
        project = runpy.run_path(str(Path(__file__).resolve().parents[1] / "project.py"))
        if state["version"] != project["VERSION"] or state["sourceUrl"] != project["SOURCE_URL"]:
            raise RuntimeError("Wrong package version or source link")
        if (state["mode"] != "demo" or not state["demoOnly"] or not state["groups"]
                or any(g["live"] or g["replies"] for g in state["groups"])
                or state["recipient"] or state["access"]["canPair"]):
            raise RuntimeError("Expected isolated sample groups")
        for path in ("/", "/rook.js", "/app.webmanifest", "/sw.js", "/icon-512.png", "/LICENSE"):
            with opener.open(url + path, timeout=5) as response:
                if response.status != 200 or not response.read():
                    raise RuntimeError(f"Missing {path}")
        request = Request(url + "/api/action", data=b'{"op":"quit","confirm":true}',
                          headers={"Content-Type": "application/json", "Origin": url,
                                   "X-Rook": state["token"]})
        with opener.open(request, timeout=5) as response:
            response.read()
        if process.wait(timeout=15) != 0 or profile.exists():
            raise RuntimeError("Demo did not exit cleanly or created a profile")
        print("Passed: native runtime, isolated demo, web assets and clean shutdown.")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path, help="Desktop archive for this OS, or its directory")
    path = parser.parse_args().archive.resolve()
    if path.is_dir():
        system = {"win32": "windows", "darwin": "macos", "linux": "linux"}[sys.platform]
        candidates = [p for p in path.glob(f"Vena-{system}-*") if p.suffix in (".zip", ".gz")]
        if len(candidates) != 1:
            parser.error("Specify one desktop archive for this system")
        path = candidates[0]
    with tempfile.TemporaryDirectory(prefix="rook-smoke-") as tmp:
        work = Path(tmp)
        check(unpack(path, work), work)
