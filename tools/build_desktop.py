# SPDX-License-Identifier: AGPL-3.0-only
"""Build a native folder with embedded Python and SimpleX on the target system."""
import argparse
import hashlib
from importlib import metadata
import os
from pathlib import Path
import platform
import runpy
import shutil
import ssl
import subprocess
import sys
import sysconfig
import tempfile

from simplex_chat import _native

ROOT = Path(__file__).resolve().parents[1]


def write_notices(path):
    """Include source locations and license files from the packaged dependencies."""
    project = runpy.run_path(str(ROOT / "project.py"))
    py = platform.python_version()
    notices = [
        f"Vena {project['VERSION']}\n{project['SOURCE_URL']}",
        "SimpleX Chat core 7.1.3.0\nhttps://github.com/simplex-chat/simplex-chat/tree/"
        "9764699e0fca7c6d226331f3043aadf80ba3a945",
        f"Python {py}\nhttps://github.com/python/cpython/tree/v{py}",
        f"{ssl.OPENSSL_VERSION}\nhttps://github.com/openssl/openssl",
    ]
    for folder in (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib"))):
        license_path = folder / "LICENSE.txt"
        if license_path.is_file():
            notices.append(license_path.read_text(encoding="utf-8"))
            break
    for name in ("simplex-chat", "aiohttp", "segno", "aiohappyeyeballs", "aiosignal", "attrs",
                 "frozenlist", "idna", "multidict", "propcache", "typing-extensions", "yarl",
                 "pyinstaller"):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if name == "typing-extensions":
                continue
            raise
        notices.append(f"{name} {dist.version}\nhttps://pypi.org/project/{name}/{dist.version}/#files")
        for item in dist.files or ():
            if ".dist-info/" in str(item) and item.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                notices.append(dist.locate_file(item).read_text(encoding="utf-8", errors="replace"))
    path.write_text("\n\n".join(notices) + "\n", encoding="utf-8")


def build(out):
    system = {"win32": "windows", "darwin": "macos", "linux": "linux"}[sys.platform]
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    name = f"Vena-{system}-{arch}"
    if os.environ.get("SIMPLEX_LIBS_DIR"):
        raise SystemExit("Unset SIMPLEX_LIBS_DIR before building with the pinned SimpleX SDK.")
    native = _native._resolve_libs_dir("sqlite")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rook-build-") as work:
        tmp = Path(work)
        folder = tmp / "out"
        notices = tmp / "THIRD-PARTY.txt"
        write_notices(notices)
        icon = ROOT / "web" / "rook-profile.png"
        args = [sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx",
                "--name", "Vena", "--log-level", "WARN", "--specpath", work,
                "--distpath", str(folder), "--workpath", str(tmp / "build"), "--paths", str(ROOT),
                "--add-data", f"{ROOT / 'LICENSE'}:.", "--add-data", f"{ROOT / 'web'}:web",
                "--add-data", f"{notices}:.", "--collect-all", "simplex_chat"]
        if system != "windows":
            args.extend(["--add-binary", f"{native}:native"])
        if system != "linux":
            args.extend(["--icon", str(icon)])
        if system == "macos":
            args.extend(["--osx-bundle-identifier", "org.rook.simplex"])
        subprocess.run([*args, str(ROOT / "tools" / "desktop.py")], cwd=ROOT, check=True)
        bundle = folder / ("Vena.app" if system == "macos" else "Vena")
        if system == "windows":
            # Keep the SDK DLLs in their own folder, as in a Python install.
            # PyInstaller's dependency scan otherwise replaces Python's libcrypto
            # with the SDK copy and the bundled _ssl extension fails to load.
            target = bundle / "_internal" / "native"
            target.mkdir()
            for dll in native.glob("*.dll"):
                shutil.copy2(dll, target)
        exe = bundle / {"windows": "Vena.exe", "macos": "Contents/MacOS/Vena", "linux": "Vena"}[system]
        log = tmp / "runtime.log"
        env = dict(os.environ, ROOK_DATA_DIR=str(tmp / "empty"), ROOK_BUILD_LOG=str(log))
        result = subprocess.run([str(exe), "--check-runtime"], cwd=tmp, env=env, timeout=60)
        if result.returncode and log.exists():
            raise SystemExit(log.read_text("utf-8"))
        result.check_returncode()
        if system == "macos":
            path = out / (name + ".zip")
            subprocess.run(["ditto", "-c", "-k", "--keepParent", str(bundle), str(path)], check=True)
        else:
            path = Path(shutil.make_archive(str(out / name), "zip" if system == "windows" else "gztar",
                                            root_dir=folder, base_dir=bundle.name))
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    path.with_name(path.name+".sha256").write_text(f"{digest}  {path.name}\n", encoding="ascii")
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    build(parser.parse_args().out.resolve())
