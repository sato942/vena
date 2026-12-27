# SPDX-License-Identifier: AGPL-3.0-only
"""Called only from the disposable lab. No production path, profile or API URL."""
import asyncio
import socket
import subprocess
import sys
import time

from aiohttp import web

from app import Rook, make_app
from rook_access import Access


async def owner_permissions(guard, gid):
    """Round-trip a connected disposable group's settings through the SDK."""
    read = dict(op="groupRead", id=gid, section="permissions")
    initial = await guard.action(read)
    choices = dict(reports=False, support=False, sessions="author", files="member",
                   comments=600, timedMessages="on", signMessages=True)
    original = {key: initial["values"][key] for key in choices}
    current = initial
    for changes in (choices, dict(comments="on", timedMessages=600), original):
        await guard.action(dict(op="groupApply", id=gid, section="permissions", action="permissions",
                                revision=current["revision"], changes=changes, confirm=True))
        current = await guard.action(read)
        assert all(current["values"][key] == value for key, value in changes.items())
    assert current["values"] == initial["values"]
    print("PASS: group owner permissions changed and restored through Guard", flush=True)


async def exercise(root):
    actions = sys.argv[-1] == "--guard-actions-network"
    lab = root / "fixture"
    assert not (lab / "Disposable").exists()
    bot = root / "guard"
    bot.mkdir()
    r = Rook(bot, demo=False)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    access = Access(port)
    runner = web.AppRunner(make_app(r, port, access), access_log=None)
    await runner.setup()
    await web.SockSite(runner, sock).start()
    proc = None
    try:
        r.connect()
        for _ in range(150):
            await asyncio.sleep(.1)
            if r.mode != "starting":
                break
        if r.mode != "preview":
            raise RuntimeError("Disposable Guard failed to start")
        api = r.mod.api
        async with r.lock:
            other = await api.api_new_group(r.uid, dict(displayName="Other", fullName=""))
            room = await api.api_new_group(r.uid, dict(displayName="Studio", fullName=""))
            gid = room["groupId"]
            link = await api.api_create_group_link(gid, "member")
            await r.refresh()
            assert not r.mod.live
        print("Temporary Guard ready in Preview", flush=True)
        flags = ["--narrow"] + (["--guard-actions-network"] if actions else [])
        proc = await asyncio.create_subprocess_exec(
            str(lab / "test.exe"), *flags, cwd=lab, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        proc.stdin.write((link + "\n").encode())
        await proc.stdin.drain()
        for _ in range(240):
            await asyncio.sleep(.25)
            if proc.returncode is not None:
                raise RuntimeError(f"Membership failed at {proc.returncode}")
            members = await api.api_list_members(gid)
            if len(members) == 1 and members[0]["memberStatus"] in ("connected", "complete"):
                break
        else:
            raise RuntimeError("Group connection timed out")
        async with r.lock:
            peer = members[0]
            assert peer["localDisplayName"] == "Linden"
            await api.api_set_members_role(gid, [peer["groupMemberId"]], "moderator")
            await api.api_delete_group_link(gid)
            review = r.mod.inbox.add(room, peer, "Review this sample", [212], "link",
                                     "A member posted a link.", time.time())
            private = r.mod.inbox.add(other, peer, "Other group", [214], "link",
                                      "A separate group.", time.time())
            for group in (other, room):
                code = await r.room_access.manage(
                    dict(op="pairRoom", id=group["groupId"], review=True, confirm=True), access)
                proc.stdin.write((code["url"] + " " + code["code"] + "\n").encode())
        await proc.stdin.drain()
        print("Disposable moderator joined", flush=True)
        for _ in range(360):
            await asyncio.sleep(.15)
            if proc.returncode is not None:
                raise RuntimeError(f"Moderator lab failed at {proc.returncode}")
            if (r.mod.inbox.get(review)["status"] == "kept"
                    and not any(g.group == gid for g in r.room_access.sessions.values())):
                break
        else:
            raise RuntimeError("Moderator did not disconnect")
        async with r.lock:
            await api.api_set_members_role(gid, [peer["groupMemberId"]], "admin")
            code = await r.room_access.manage(
                dict(op="pairRoom", id=gid, review=True, editRules=True, manageMembers=True, confirm=True), access)
            proc.stdin.write((code["url"] + " " + code["code"] + "\n").encode())
            if actions:
                second = await api.api_create_group_link(gid, "member")
                proc.stdin.write((second + "\n").encode())
        await proc.stdin.drain()
        if actions:
            for _ in range(360):
                await asyncio.sleep(.2)
                if proc.returncode is not None:
                    raise RuntimeError(f"Member lab failed at {proc.returncode}")
                if any(g.group == gid and g.record for g in r.room_access.sessions.values()):
                    break
            else:
                raise RuntimeError("No temporary Preview member record")
            async with r.lock:
                await api.api_delete_group_link(gid)
                members = await api.api_list_members(gid)
                if (len(members) != 2 or {m["localDisplayName"] for m in members} != {"Linden", "Sable"}
                        or r.mod.live or r.mod.rules.get(gid)[1] != 1):
                    raise RuntimeError("Unexpected disposable group state")
                subject = next(m for m in members if m["localDisplayName"] == "Sable")
                await r.action(dict(op="enable", id=gid, revision=1, confirm=True))
                print("Temporary Guard enabled for two disposable members", flush=True)
                proc.stdin.write(b"1")
                await proc.stdin.drain()
        proc.stdin.close()
        result = await asyncio.wait_for(proc.wait(), 90)
        if result:
            raise RuntimeError(f"Guard lab failed at {result}")
        if actions:
            async with r.lock:
                await owner_permissions(r, gid)
                await r.action(dict(op="disable", id=gid))
                mid = subject["groupMemberId"]
                row = r.members.find(gid, mid)
                assert row["warnings"] == 1 and row["strikes"] == 1 and row["until"] is None
                assert [item["action"] for item in r.members.history()
                        if item["gid"] == gid and item["mid"] == mid] == ["lift", "ban", "strike", "warn"]
                assert not next(m for m in await api.api_list_members(gid)
                                if m["groupMemberId"] == mid)["blockedByAdmin"]
                print("PASS: temporary warning delivered, strike, five-minute block and lift verified")
        assert not r.mod.live
        assert r.mod.inbox.get(review)["status"] == "kept"
        assert r.mod.inbox.get(private)["status"] == "pending"
        saved, revision = r.mod.rules.get(gid)
        assert saved["links_action"] == "warn"
        assert revision == (1 if actions else 7)
        if not actions:
            assert saved["wait_minutes"] == 17
            print("PASS: one custom posting wait saved after review in Preview")
            assert saved["escalate"] and saved["escalation_mode"] == "per_rule"
            assert saved["escalation_warn"] == ["links"] and not saved["escalation_skip"]
            assert saved["escalation_custom"] == {"links": ["warn", "ban_86400", "repeat"]}
            assert saved["escalation_steps"] == ["warn", "ban_3600", "repeat"]
            print("PASS: custom link steps saved in Preview, defaults and other rules unchanged")
        assert r.mod.rules.get(other["groupId"])[1] == 0
        assert not any(g.group == gid for g in r.room_access.sessions.values())
        print("PASS: wrong room refused, scoped review, Admin rule change in Preview, draft restored, disconnect verified")
    finally:
        if proc and proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 12)
            except TimeoutError:
                proc.terminate()
                await proc.wait()
        await runner.cleanup()
