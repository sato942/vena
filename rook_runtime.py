# SPDX-License-Identifier: AGPL-3.0-only
"""Keep private profiles outside installed application files."""
import os
from pathlib import Path
import sys


BASE = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))
ROOT = BASE / "rook_assets" if (BASE / "rook_assets").is_dir() else BASE


def data_directory():
    if os.environ.get("ROOK_DATA_DIR"):
        return Path(os.environ["ROOK_DATA_DIR"]).expanduser().resolve()
    if not FROZEN and ROOT == BASE:
        return ROOT / "state"  # Existing source installs keep their SimpleX identity.
    home = Path.home()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local")) / "Rook"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Rook"
    path = Path(os.environ.get("XDG_DATA_HOME", ""))
    return (path if path.is_absolute() else home / ".local" / "share") / "rook"


def native_setup():
    if FROZEN:
        os.environ["SIMPLEX_LIBS_DIR"] = str(ROOT / "native")


def check_runtime():
    """Check native loading without creating a profile or connecting to a group."""
    from simplex_chat import _native
    _native.lib_for("sqlite")
    print(f"Vena runtime ready ({sys.platform}, SQLite)", flush=True)
