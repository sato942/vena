# SPDX-License-Identifier: AGPL-3.0-only
"""Disposable Vena membership and XFTP checks. Never accept a user link or path to a store."""

import ctypes as c
import hashlib
import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile

if not __debug__ or os.name != "nt":
    raise SystemExit("Use normal Python on Windows")
if __name__ != "__main__":
    raise SystemExit("Run this fixture as a separate process")

scripts = pathlib.Path(__file__).resolve().parent
live = scripts.parent
base = live.parent
guard = sys.argv[-1] in ("--guard-network", "--guard-actions-network")
files = sys.argv[-1] == "--files-network"
read_bench = sys.argv[-1] == "--read-bench"
people = guard or files or sys.argv[-1] in (
    "--people", "--profiles", "--history", "--people-network", "--members-network", "--bulk-network", "--mentions-network",
    "--admission-network", "--unread-network", "--channels-network", "--posts-network", "--timers-network",
    "--expiry-network", "--list-bench", "--scroll-bench",
)
if len(sys.argv) != 4 + int(people or read_bench):
    raise SystemExit("Expected path to libs, yyjson and miniz")
libs, yyjson, miniz = [pathlib.Path(s).resolve() for s in sys.argv[1:4]]
desktop = pathlib.Path(os.environ["ProgramFiles"]) / "SimpleX" / "app" / "resources"


def require(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected.lower():
        raise RuntimeError("Check installed Desktop or test dependency version")


if not people and not read_bench:
    require(
        desktop / "libsimplex.dll",
        "AEBF3D15193FE1974C7F3A3265D01B4CB63E9D0F8FBCE32500AA601FFDF44092",
    )
    require(
        desktop / "libcrypto-3-x64.dll",
        "B4FF21EA42B217D201071C12594F832F9C3AD13CA1EF22BC0A993709F06372C3",
    )
require(
    libs / "libsimplex.dll",
    "9D5D1C324828518D6C7AA9A750DB0C92AF527FC7F1BC36F5360BE727B8CC6789",
)
require(
    libs / "libcrypto-3-x64.dll",
    "4BDB1D26D8B76A1E072897A9546AE5B8ED6E0681AF10E2D00AE6D2C20F1FFF28",
)


def build(root):
    fixture = root / "fixture"
    fixture.mkdir()
    for folder, names in [
        (base, ("host.blood", "paint.blood", "art.png", "app.png")),
        (
            live,
            (
                "bridge.hpp",
                "migration.hpp",
                "people.hpp",
                "permissions.hpp",
                "permissions.blood",
                "channels.hpp",
                "pictures.hpp",
                "picture_edit.hpp",
                "pictures.blood",
                "channels.blood",
                "member_contact.hpp",
                "identities.hpp",
                "identities.blood",
                "people.blood",
                "batch.blood",
                "post_batch.hpp",
                "post_batch.blood",
                "account.hpp",
                "account.blood",
                "item.hpp",
                "item.blood",
                "guard.hpp",
                "guard.blood",
                "guard_members.blood",
                "hosting.hpp",
                "hosting.blood",
                "attachment.hpp",
                "attachment.blood",
                "share.hpp",
                "share.blood",
                "commands.hpp",
                "commands.blood",
                "mentions.hpp",
                "mentions.blood",
                "group_menu.hpp",
                "group_menu.blood",
                "connect.hpp",
                "connect.blood",
                "catalog.hpp",
                "catalog.blood",
                "network.hpp",
                "network.blood",
                "package.blood",
                "session.blood",
                "view.blood",
                "menu.blood",
            ),
        ),
        (miniz, ("miniz.c", "miniz.h")),
        (yyjson, ("yyjson.c", "yyjson.h")),
    ]:
        for name in names:
            shutil.copyfile(folder / name, fixture / name)
    (fixture / "core").mkdir()
    for name in ("libsimplex.dll", "libcrypto-3-x64.dll"):
        shutil.copyfile(libs / name, fixture / "core" / name)

    def code(path):
        return path.read_text(encoding="utf8")

    def save(name, value):
        (fixture / name).write_text(value, encoding="utf8")

    save("core.h", "#define VENA_LAB 1\n" + code(live / "core.h"))
    if sys.argv[-1] == "--channels-network":
        save("relay_test.hpp", code(scripts / "relay_test.hpp"))
        save("core.h", "#define VENA_CHANNEL_LAB 1\n" + code(fixture / "core.h"))
    save(
        "main.blood",
        code(live / "main.blood").split("pub fn main()")[0]
        + "\n"
        + code(scripts / ("guard.blood" if guard else "files.blood" if files else "people.blood" if people else "driver.blood")),
    )
    cpp = code(base / "window.cpp")
    assert "headless=false;" in cpp
    cpp = cpp.replace("headless=false;", "headless=true;")
    if not people:
        cpp = cpp.replace('420:arg(L"--compact")?950:1380', '345:arg(L"--compact")?950:850')
        cpp = cpp.replace("820:894;", "490:630;")
    save("window.cpp", cpp + "\n" + code(scripts / "driver.hpp")
         + ("\n" + code(scripts / "people.hpp") if people else ""))
    subprocess.run(
        ["blood", "build", "--release", "-o", str(fixture / "test.exe")],
        cwd=fixture,
        check=True,
    )


def test_people(root):
    fixture = root / "fixture"
    if sys.argv[-1] in ("--list-bench", "--scroll-bench"):
        subprocess.run([str(fixture / "test.exe"), sys.argv[-1]], cwd=fixture,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=120, check=True)
        print((fixture / (sys.argv[-1][2:].split("-")[0] + ".csv")).read_text(encoding="ascii"))
        return
    cases = [("wide", []), ("small", ["--narrow", "--light"])]
    if sys.argv[-1] == "--history":
        cases = [("history", ["--history"]), ("scrollback", ["--history", "--narrow", "--light"])]
    if sys.argv[-1] == "--profiles":
        cases = [("profiles", ["--profiles"]), ("picker", ["--profiles", "--narrow", "--light"])]
    if sys.argv[-1] == "--people-network":
        cases.append(("network", ["--network"]))
    if sys.argv[-1] == "--members-network":
        cases = [("outgoing", ["--network", "--outgoing"]),
                 ("incoming", ["--network", "--incoming", "--narrow", "--light"])]
    if sys.argv[-1] == "--admission-network":
        cases = [("admission", ["--network", "--admission"])]
    if sys.argv[-1] == "--bulk-network":
        cases = [("bulk", ["--network", "--bulk"]), ("bulk-small", ["--network", "--bulk", "--narrow", "--light"])]
    if sys.argv[-1] == "--mentions-network":
        cases = [("mention", ["--network", "--bulk", "--mentions"]),
                 ("mention-small", ["--network", "--bulk", "--mentions", "--narrow", "--light"])]
    if sys.argv[-1] == "--unread-network":
        cases = [("unread", ["--network", "--unread"])]
    if sys.argv[-1] == "--posts-network":
        cases = [("posts", ["--network", "--posts"]),
                 ("posts-small", ["--network", "--posts", "--narrow", "--light"])]
    if sys.argv[-1] == "--timers-network":
        cases = [("timers", ["--network", "--timers"]),
                 ("timers-small", ["--network", "--timers", "--narrow", "--light"])]
    if sys.argv[-1] == "--expiry-network":
        cases = [("expiry", ["--network", "--timers", "--expiry", "--narrow", "--light"])]
    if sys.argv[-1] == "--channels-network":
        cases = [("owner", ["--network", "--channels"]),
                 ("channels", ["--network", "--channels", "--narrow", "--light"])]
    if files:
        cases = [("files", ["--network"])]
    for name, flags in cases:
        lab = root / name
        lab.mkdir()
        sample = secrets.token_bytes(384 * 1024)
        (lab / "Studio sample.bin").write_bytes(sample)
        shutil.copyfile(base / "app.png", lab / "Portrait.png")
        shutil.copyfile(fixture / "test.exe", lab / "test.exe")
        shutil.copytree(fixture / "core", lab / "core")
        p = subprocess.run(
            [str(lab / "test.exe"), *flags], cwd=lab, timeout=205,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        print("Members", name, p.returncode, flush=True)
        if p.returncode:
            raise RuntimeError("Members " + name + " failed")
        if "--profiles" in flags:
            restart = subprocess.run(
                [str(lab / "test.exe"), "--profiles-restart"], cwd=lab, timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            print("Restart profiles", restart.returncode, flush=True)
            restart.check_returncode()
        if name == "wide" and not files:
            for flag in ("--net-restored", "--net-defaults", "--net-damaged"):
                if flag == "--net-damaged":
                    prefs = lab / "Disposable" / "network.prefs"
                    assert prefs.is_file() and not prefs.is_symlink()
                    prefs.write_bytes(b"invalid test data")
                run = subprocess.run(
                    [str(lab / "test.exe"), flag], cwd=lab, timeout=50,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                print("Restart", flag, run.returncode, flush=True)
                run.check_returncode()
        if files:
            for output in ("Studio sample.bin", "Export.bin", "Received.bin"):
                assert (lab / output).read_bytes() == sample, "Attachment data mismatch"
            managed = list((lab / "Disposable" / "simplex_v1_files").glob("*.bin"))
            assert len(managed) >= 2
            assert all(p.read_bytes() != sample for p in managed)
            print("Both directions matched. Both local copies differ from plaintext.")


if people:
    with tempfile.TemporaryDirectory(prefix="VenaMembers-") as workspace:
        root = pathlib.Path(workspace)
        build(root)
        if guard:
            import asyncio
            sys.path.insert(0, str(base.parent))
            from guard_test import exercise
            asyncio.run(exercise(root))
        else:
            test_people(root)
    raise SystemExit(0)


dll = c.CDLL(str((libs if read_bench else desktop) / "libsimplex.dll"), winmode=0x900)
rt = c.CDLL("ucrtbase")
v = c.c_void_p
t = c.c_char_p
rt.free.argtypes = [v]
for f, a in [
    ("chat_migrate_init", [t, t, t, c.POINTER(v)]),
    ("chat_send_cmd", [v, t]),
    ("chat_recv_msg_wait", [v, c.c_int]),
    ("chat_close_store", [v]),
]:
    fn = getattr(dll, f)
    fn.argtypes = a
    fn.restype = v
args = [b"lab", b"+RTS", b"-A4m", b"-H16m", b"--install-signal-handlers=no"]
argv = c.cast((t * 6)(*args, None), c.POINTER(t))
dll.hs_init_with_rtsopts(c.byref(c.c_int(len(args))), c.byref(argv))


def read(ptr):
    if not ptr:
        raise RuntimeError("null pointer")
    try:
        b = c.string_at(ptr)
        if b:
            return json.loads(b)
        return {}
    finally:
        rt.free(ptr)


def req(a, s, tag=None):
    r = read(dll.chat_send_cmd(a, s.encode()))
    x = r.get("result", {})
    if not x or tag and x.get("type") != tag:
        print(
            "unexpected",
            s.split()[0],
            list(r.keys()),
            x.get("type"),
            r.get("error", {}).get("errorType", {}).get("type"),
        )
        raise RuntimeError("command")
    return x


def wait(a, tag):
    end = time.monotonic() + 44
    while time.monotonic() < end:
        r = read(dll.chat_recv_msg_wait(a, 250000))
        e = r.get("event", r.get("result", {}))
        if e.get("type") == tag:
            return e
    raise RuntimeError("timeout")


def init(d, name, key):
    a = v()
    r = read(
        dll.chat_migrate_init(
            str(d / name).encode(), key.encode(), b"yesUp", c.byref(a)
        )
    )
    assert r["type"] == "ok"
    return a


def stop(a):
    print(req(a, "/_stop")["type"])
    assert not read(dll.chat_close_store(a))


def new(d, name, key):
    a = init(d, name, key)
    req(
        a,
        "/_create user "
        + json.dumps(
            dict(
                profile=dict(displayName=name, fullName=""),
                userChatRelay=False,
                clientService=False,
                pastTimestamp=False,
            )
        ),
        "activeUser",
    )
    req(
        a,
        "/set file paths "
        + json.dumps(
            dict(
                appFilesFolder=str(d / name / "files"),
                appTempFolder=str(d / name / "temp"),
                appAssetsFolder=str(d / name / "assets"),
            )
        ),
        "cmdOk",
    )
    req(a, "/_start main=on", "chatStarted")
    return a


def benchmark_badges(folder):
    """Isolate the two core reads, including JSON decoding, in an empty fixture."""
    import statistics

    a = new(folder, "Reader", secrets.token_hex(24))
    all_chats = '/_get chats 1 {"type":"filters","favorite":false,"unread":false}'
    badge = "/_get chat #1 initial=1"

    def sample(command):
        start = time.perf_counter()
        response = req(a, command)
        elapsed = 1000 * (time.perf_counter() - start)
        if command == badge:
            assert response["chat"]["chatStats"]["unreadCount"] == 0
            assert response["navInfo"]["afterUnread"] == 0
        else:
            assert len(response["chats"]) >= count
        return elapsed

    try:
        print("groups,request,median_ms,p95_ms")
        for count in range(1, 121):
            profile = dict(displayName=f"Studio{count}", fullName="")
            req(a, "/_group 1 " + json.dumps(profile), "groupCreated")
            if count not in (1, 30, 120):
                continue
            results = {all_chats: [], badge: []}
            for command in results:
                sample(command)
            for turn in range(24):
                for command in (reversed(results) if turn % 2 else results):
                    results[command].append(sample(command))
            for command, values in results.items():
                label = "all" if command == all_chats else "badge"
                print(f"{count},{label},{statistics.median(values):.3f},{sorted(values)[22]:.3f}")
    finally:
        stop(a)


if read_bench:
    with tempfile.TemporaryDirectory(prefix="VenaBadge-") as workspace:
        benchmark_badges(pathlib.Path(workspace))
    raise SystemExit(0)


def connect(d, source):
    peer = new(d, "Echo", secrets.token_hex(24))
    inv = req(source, "/_connect 1", "invitation")["connLinkInvitation"]
    req(peer, "/connect " + inv.get("connShortLink", inv["connFullLink"]))

    def contact(a, name):
        r = req(
            a,
            '/_get chats 1 {"type":"filters","favorite":false,"unread":false}',
            "apiChats",
        )
        for row in r["chats"]:
            other = row["chatInfo"].get("contact", {})
            if (
                other.get("localDisplayName") == name
                and other.get("activeConn", {}).get("connStatus", {}).get("type")
                == "ready"
            ):
                return "@" + str(other["contactId"])

    for _ in range(100):
        ref = contact(peer, "Original")
        back = contact(source, "Echo")
        if ref and back:
            break
        time.sleep(0.4)
    if not (ref and back):
        raise RuntimeError("peer not ready")
    send(peer, ref, "Direct history")
    wait_for(source, back, "Direct history")
    return peer, ref


def send(c, ref, message):
    req(
        c,
        "/_send "
        + ref
        + " json "
        + json.dumps([dict(msgContent=dict(type="text", text=message), mentions={})]),
        "newChatItems",
    )


def wait_for(c, ref, message):
    for _ in range(80):
        r = req(c, "/_get chat " + ref + " count=20", "apiChat")
        if (
            sum(row["meta"]["itemText"] == message for row in r["chat"]["chatItems"])
            == 1
        ):
            return
        time.sleep(0.3)
    raise RuntimeError("delivery failed")


def example(d, key):
    a = new(d, "Original", key)
    peer, ref = connect(d, a)
    g = req(a, '/_group 1 {"displayName":"Sample","fullName":""}', "groupCreated")[
        "groupInfo"
    ]["groupId"]
    req(
        a,
        "/_send #"
        + str(g)
        + ' json [{"msgContent":{"type":"text","text":"Disposable history"},"mentions":{}}]',
        "newChatItems",
    )
    (d / "Original" / "assets" / "wallpapers").mkdir(exist_ok=True)
    (d / "Original" / "files" / "sample.txt").write_text("Test attachment")
    print(req(a, "/_stop")["type"])
    print(
        req(
            a,
            "/_db export "
            + json.dumps(
                dict(archivePath=str(d / "archive.zip"), parentTempDirectory=str(d))
            ),
            "archiveExported",
        ).keys()
    )
    assert not read(dll.chat_close_store(a))
    with zipfile.ZipFile(d / "archive.zip") as z:
        print([(i.filename, i.file_size) for i in z.infolist()])
    send(peer, ref, "After move")
    return peer, ref


def upload(d):
    a = new(d, "Uploader", secrets.token_hex(20))
    time.sleep(2)
    shutil.copyfile(d / "archive.zip", d / "Uploader" / "files" / "export.zip")
    req(a, "/_upload 1 export.zip", "sndStandaloneFileCreated")
    link = wait(a, "sndStandaloneFileComplete")["rcvURIs"][0]

    data = dict(networkConfig=dict(hostMode="public", requiredHostMode=True))
    return a, link + "&data=" + urllib.parse.quote_plus(
        json.dumps(data, separators=(",", ":"))
    )


def test(root):
    with tempfile.TemporaryDirectory(prefix="lab-", dir=root) as raw:
        d = pathlib.Path(raw)
        key = secrets.token_hex(24)
        peer, ref = example(d, key)

        def digests():
            return [
                hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(d.glob("Original_*.db"))
            ]

        original = digests()
        lab = d / "receiver"
        lab.mkdir()
        exe = lab / "test.exe"
        shutil.copyfile(root / "fixture" / "test.exe", exe)
        shutil.copytree(root / "fixture" / "core", lab / "core")
        data = lab / "Disposable"
        dest = data / "Migrated"

        def run(phase, creds, *flags):
            p = subprocess.run(
                [str(exe), *flags],
                cwd=lab,
                input=creds.encode(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=165,
            )
            print(phase, "result", p.returncode, flush=True)

            if p.returncode:
                raise RuntimeError(phase + " failed")
            assert not list(data.glob("Move-*"))
            assert original == digests()

        a, link = upload(d)
        try:
            run("cancel", link + "\n" + key + "\n", "--cancel", "--narrow", "--light")
            assert not dest.exists()
            run("commit", link + "\n" + key + "\n")
            assert (
                dest / "simplex_v1_files" / "sample.txt"
            ).read_text() == "Test attachment"
            wait_for(peer, ref, "Vena reply")
            print("Two-way direct exchange verified")
            run("restart", key + "\n", "--resume")
            run("second profile", key + "\n", "--resume", "--second-profile")
            print("PASS")
        finally:
            stop(a)
            stop(peer)


with tempfile.TemporaryDirectory(prefix="VenaXFTP-") as workspace:
    root = pathlib.Path(workspace)
    build(root)
    test(root)
