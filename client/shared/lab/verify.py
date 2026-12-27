# SPDX-License-Identifier: AGPL-3.0-only
"""Windows smoke test. Opens two temporary windows and sends to a new, empty group."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
from queue import Queue
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
import uuid

user = c.windll.user32


def window(pid):
    handles = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(handle, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(handle, c.byref(owner))
        if owner.value == pid and user.IsWindowVisible(handle):
            name = c.create_unicode_buffer(100)
            user.GetClassNameW(handle, name, 99)
            if name.value == "VenaSharedTest":
                handles.append(handle)
        return True

    user.EnumWindows(visit, 0)
    for handle in handles:
        editor = user.FindWindowExW(handle, 0, "EDIT", None)
        if editor and user.IsWindowVisible(editor):
            return editor
    return None


def until(probe):
    end = time.monotonic() + 6
    while time.monotonic() < end:
        value = probe()
        if value:
            return value
        time.sleep(0.04)
    raise TimeoutError("The expected window or message did not appear")


def test(folder, runtime):
    app = Path(os.environ["ProgramFiles"]) / "SimpleX" / "app"
    lab = folder / ("VenaLab-" + str(uuid.uuid4()))
    lab.mkdir()
    classes = folder / "classes"
    classes.mkdir()
    shutil.copyfile(runtime / "VenaShared.exe", folder / "VenaShared.exe")
    cp = f"{classes};{runtime / 'shared.jar'};{app / '*'}"
    subprocess.run(["javac", "-proc:none", "-encoding", "utf-8", "-cp", cp, "-d", classes,
                    Path(__file__).with_name("Probe.java")], check=True)
    env = dict(os.environ, USERPROFILE=str(lab), APPDATA=str(lab / "roaming"),
               LOCALAPPDATA=str(lab / "local"), TMP=str(lab), TEMP=str(lab))
    cmd = ["java", "-Xms24m", "-Xmx320m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1",
           "-XX:ActiveProcessorCount=4", "--enable-native-access=ALL-UNNAMED", "-Dfile.encoding=UTF-8",
           f"-Duser.home={lab}", f"-Djava.io.tmpdir={lab}", f"-Dcompose.application.resources.dir={app / 'resources'}",
           f"-Dskiko.library.path={app}", "-Djpackage.app-version=7.1.10",
           "-Dcompose.application.configure.swing.globals=true", "-cp", cp, "vena.Probe"]
    replies = Queue()
    with subprocess.Popen(cmd, env=env, cwd=lab, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace") as proc:
        def read():
            for line in proc.stdout:
                if line.startswith("VTEST:"):
                    replies.put(line[6:].strip())
            replies.put("closed")

        def request(message):
            proc.stdin.write(message + "\n")
            proc.stdin.flush()
            return replies.get(timeout=8)

        Thread(target=read, daemon=True).start()
        try:
            if replies.get(timeout=25) != "ready" or request("guard") != "ok":
                raise RuntimeError("Startup or command restrictions failed")
            first = int(request("toggle"))
            editor = until(lambda: window(first))
            if request("send Desktop sample") != "ok":
                raise RuntimeError("Desktop send failed")
            # Target only the EDIT control owned by this test's child process.
            if window(first) != editor:
                raise RuntimeError("Test window changed")
            user.SendMessageW(editor, 0x000C, 0, "Vena sample")  # WM_SETTEXT
            time.sleep(0.08)
            user.PostMessageW(editor, 0x0100, 13, 1)  # Enter
            until(lambda: request("count Vena sample") == "1")
            if request("count Desktop sample") != "1":
                raise RuntimeError("Desktop item missing or duplicated")
            request("shortcut")
            until(lambda: not window(first))
            second = int(request("shortcut"))
            until(lambda: window(second))
            if second == first or request("count Vena sample") != "1":
                raise RuntimeError("Reconnect failed")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
                raise
        if proc.returncode or window(second):
            raise RuntimeError("Session did not close cleanly")
    print("Passed disposable group, both sends, F8 reconnect, command restrictions and shutdown")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.platform.startswith("win"):
        raise SystemExit("Run on Windows with the shared build directory as the argument.")
    with tempfile.TemporaryDirectory(prefix="VenaCheck-") as folder:
        test(Path(folder), Path(sys.argv[1]).resolve() / "runtime")
