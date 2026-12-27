# SPDX-License-Identifier: AGPL-3.0-only
"""Package reviewed source files only, even in a folder with a connected profile."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".gitignore", "LICENSE", "README.md", "CONTRIBUTING.md", "Start Vena.cmd", "Start Rook.cmd", "requirements.txt",
    "app.py", "desk.py", "disguises.py", "group_control.py", "members.py", "moderation.py", "posting_wait.py", "raid_protection.py",
    "name_protection.py", "project.py", "replies.py", "rules.py", "rook_access.py", "room_access.py", "room_rules.py", "room_members.py", "rook_runtime.py",
    ".dockerignore", "Dockerfile", "compose.yaml", "compose.remote.yaml", "pyproject.toml",
    "test_automation.py", "test_desk.py", "test_group_control.py", "test_rook.py",
    "test_rules.py", "test_startup.py", "test_names.py", "test_access.py", "test_room_access.py",
    "web/controls.js", "web/desk.js", "web/groups.js", "web/index.html",
    "web/rook-profile.png", "web/rook.css", "web/rook.js", "web/rook.svg", "web/tools.js",
    "web/app.webmanifest", "web/sw.js", "web/login.html", "web/login.js", "web/offline.html",
    "web/icon-192.png", "web/icon-512.png",
    "docs/development.md", "docs/guide.md", "docs/inbox.png", "docs/install.md", "tools/build_release.py",
    "tools/desktop.py", "tools/build_desktop.py", "tools/smoke_desktop.py", ".github/workflows/packages.yml",
)


def build(out=None):
    out = out or ROOT / "dist"
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "Vena-source.zip"
    sources = []
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.resolve() != path:
            raise SystemExit(f"Missing or redirected release file: {name}")
        sources.append((path, "Vena/" + name))

    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for path, name in sources:
            package.write(path, name)
    digest = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(f"{archive.name} ({len(sources)} files)  SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    build(parser.parse_args().out)
