# SPDX-License-Identifier: AGPL-3.0-only
"""Desktop launch point. The default browser is Vena's only window."""
import os
import sys
import traceback


if __name__ == "__main__":
    # Windowed Windows builds have no standard streams. Libraries can still write to them.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    try:
        from app import main
        main()
    except (Exception, SystemExit) as error:
        if isinstance(error, SystemExit) and isinstance(error.code, int):
            raise
        if "--check-runtime" in sys.argv and os.environ.get("ROOK_BUILD_LOG"):
            with open(os.environ["ROOK_BUILD_LOG"], "w", encoding="utf-8") as log:
                traceback.print_exc(file=log)
        elif sys.platform == "win32" and "--headless" not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(error), "Vena", 0x10)
        else:
            traceback.print_exc()
        sys.exit(1)
