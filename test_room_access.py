# SPDX-License-Identifier: AGPL-3.0-only
"""Guard room protocol with a disposable store, loopback HTTP and a synthetic roster."""
import socket
import shutil
import ssl
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, patch

from aiohttp import ClientSession, web

from app import Rook, make_app
from moderation import group_details
from rook_access import Access


def member(gid, ident, role):
    return dict(groupId=gid, groupMemberId=ident, memberId=f"test-{gid}-{ident}",
                memberRole=role, localDisplayName="Fixture", memberStatus="connected")


def example(folder):
    r = Rook(Path(folder), demo=False)
    r.mode = "preview"
    r.uid = 1
    group = dict(groupId=91, localDisplayName="Studio", membership=member(91, 7, "admin"))
    r.groups.update({91: group_details(group), 92: dict(name="Unrelated")})
    api = r.mod.api = AsyncMock()
    api.api_get_chat.return_value = dict(chatInfo=dict(type="group", groupInfo=group))
    api.api_list_members.return_value = [member(91, 8, "owner"), member(91, 9, "member")]
    for gid in (91, 92):
        r.mod.inbox.add(dict(groupId=gid, localDisplayName="Studio"), member(gid, 9, "member"),
                        "Review this" if gid == 91 else "Private", [22], "link", "Link", time.time())
    return r


class RoomTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = example(tmp.name)
        self.folder = Path(tmp.name)
        self.grants = self.r.room_access
        self.client = ClientSession()
        self.addAsyncCleanup(self.client.close)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        self.access = Access(port)
        self.url = self.access.local
        runner = web.AppRunner(make_app(self.r, port, self.access), access_log=None)
        self.runner = runner
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.SockSite(runner, sock).start()

    async def admin(self, op="pairRoom", **extra):
        async with self.client.post(self.url+"/api/action", json=dict(op=op, id=91, **extra),
                                    headers={"X-Rook": self.r.token}) as resp:
            self.assertEqual(resp.status, 200)
            return (await resp.json())["result"]

    async def room(self, token, op="inbox", expected=200, **extra):
        if op != "pair":
            extra.setdefault("member", "test-91-8")
        async with self.client.post(self.url+"/api/room", json=dict(op=op, **extra),
                                    headers={"Authorization": "Vena-Room "+token}) as resp:
            self.assertEqual(resp.status, expected)
            if expected == 200:
                return await resp.json()

    async def pair(self, review=False, edit=False, manage=False):
        code = (await self.admin(review=review, editRules=edit, manageMembers=manage, confirm=True))["code"]
        paired = await self.room(code, "pair")
        self.assertEqual(set(paired), {"session", "bot"})
        self.assertEqual(paired["bot"], "test-91-7")
        await self.room(code, "pair", 401)
        return paired["session"]

    async def record(self, key, label=None):
        record = await self.room(key, "record", target="test-91-9")
        if label:
            return next(c["token"] for c in record["choices"] if c["label"] == label)
        return record

    async def test_member_access_requires_its_own_grant_and_preview_has_no_actions(self):
        for review, edit in [(False, False), (True, False), (True, True)]:
            key = await self.pair(review, edit)
            self.assertNotIn("manageMembers", await self.room(key))
            await self.room(key, "record", 403, target="test-91-9")
            await self.room(key, "applyMember", 403)
        key = await self.pair(True, manage=True)
        self.assertTrue((await self.room(key))["manageMembers"])
        await self.room(key, "policy", 403)
        await self.room(key, "record", 400, gid=92)
        for bad in ("test-92-9", "test-91-8", "test-91-7", 9):
            await self.room(key, "record", 409, target=bad)
        api = self.r.mod.api
        actor, target = api.api_list_members.return_value
        target["memberRole"] = "moderator"
        await self.room(key, "record", 409, target="test-91-9")
        target.update(memberRole="member", blockedByAdmin=False)
        self.assertEqual(await self.record(key), dict(name="Fixture", live=False, warnings=0,
                         strikes=0, steps=0, status="", choices=[]))
        self.r.mod.arm(91)
        await self.room(key, "applyMember", 409, confirm=True, live=True, choice="strike")
        actor["memberRole"] = "moderator"
        await self.room(key, "record", 403, target="test-91-9")
        await self.room(key, expected=401)
        self.assertIsNone(self.r.members.find(91, 9))

    async def test_one_reviewed_action_and_no_cross_member_or_live_session_reuse(self):
        key = await self.pair(True, True, True)
        mod = self.r.mod
        mod.arm(91)
        api = mod.api
        actor, target = roster = api.api_list_members.return_value
        for change in ("confirm", "live", "rename", "rearm", "record", "inbox", "role", "actor", "steps"):
            choice = await self.record(key, "Add strike")
            if change == "rename":
                target["localDisplayName"] = "New name"
            if change == "rearm":
                mod.arm(91)
            if change == "record":
                await self.record(key)
            if change == "inbox":
                await self.room(key)
            if change == "steps":
                self.r.members.mark(91, 9, "step")
            if change in ("role", "actor"):
                fresh = [dict(m) for m in roster]
                fresh[int(change == "role")]["memberRole"] = "moderator"
                api.api_list_members.side_effect = [roster, fresh]
            await self.room(key, "applyMember", 409, choice=choice, confirm=change!="confirm", live=change!="live")
            api.api_list_members.side_effect = None
        self.assertIsNone(self.r.members.find(91, 9))
        choice = await self.record(key, "Add strike")
        await self.room(key, "applyMember", 400, choice=choice, confirm=True, live=True, mid=99)
        await self.room(key, "applyMember", choice=choice, confirm=True, live=True)
        await self.room(key, "applyMember", 409, choice=choice, confirm=True, live=True)
        self.assertEqual(self.r.members.find(91, 9)["strikes"], 1)
        self.assertIsNone(self.r.members.find(92, 9))

    async def test_member_warning_counters_and_guard_owned_blocks(self):
        key = await self.pair(True, manage=True)
        mod = self.r.mod
        mod.arm(91)
        api = mod.api
        target = api.api_list_members.return_value[1]
        target.update(localDisplayName="A B", blockedByAdmin=True)
        external = await self.record(key)
        self.assertEqual(external["status"], "Blocked outside Guard")
        self.assertFalse(any(c["block"] or c["label"] == "Lift block" for c in external["choices"]))
        target["blockedByAdmin"] = False
        api.api_send_messages.return_value = [api.api_get_chat.return_value]
        async def apply(label, expected=200, **extra):
            choice = await self.record(key, label)
            await self.room(key, "applyMember", expected, choice=choice, confirm=True, live=True, **extra)
        await apply("Warn in group", 409, reason="  ")
        await apply("Warn in group", 409, reason="x"*241)
        await apply("Warn in group", reason="Read the rules")
        api.api_send_messages.assert_awaited_once_with(["group", 91], [
            dict(msgContent=dict(type="text", text="@'A B' Read the rules"), mentions={"A B": 9})])
        await apply("Add strike")
        self.r.members.mark(91, 9, "step", "links")
        self.r.members.mark(91, 9, "step", "rate")
        await apply("Reset escalation")
        record = await self.record(key)
        self.assertEqual((record["warnings"],record["strikes"],record["steps"]), (1,1,0))
        await apply("Undo warning")
        await apply("Undo strike")
        def update(gid, ids, block):
            self.assertEqual((gid, ids), (91, [9]))
            target["blockedByAdmin"] = block
        api.api_block_members_for_all.side_effect = update
        for duration in ("for 5 minutes", "until lifted"):
            await apply("Block " + duration)
            self.assertTrue(target["blockedByAdmin"])
            self.assertEqual(self.r.members.find(91, 9)["until"] == 0, duration == "until lifted")
            await apply("Lift block")
            self.assertFalse(target["blockedByAdmin"])
        record = await self.record(key)
        self.assertEqual((record["warnings"],record["strikes"],record["steps"]), (0,0,0))

    @staticmethod
    def option(policy, name="All links", value="Warn"):
        row = next(r for r in policy["rules"] if r["label"] == name)
        return next(c for c in row["choices"] if c["label"] == value)

    async def test_room_rule_grant_is_separate_and_rechecked(self):
        for review in (False, True):
            key = await self.pair(review)
            await self.room(key, "policy", 403)
            await self.room(key, "applyPolicy", 403)
        key = await self.pair(True, True)
        self.assertTrue((await self.room(key))["editRules"])
        await self.room(key, "policy", 400, gid=92)
        await self.room(key, "applyPolicy", 400, config={"links_action": "warn"})
        await self.room(key, "enable", 403)
        policy = await self.room(key, "policy")
        choice = self.option(policy)["token"]
        self.assertTrue(choice)
        self.assertFalse(self.option(policy, "Restricted domains")["token"])
        self.r.mod.api.api_list_members.return_value[0]["memberRole"] = "moderator"
        await self.room(key, "applyPolicy", 403, live=False, confirm=True, choice=choice)
        await self.room(key, expected=401)
        self.assertEqual(self.r.mod.rules.get(91)[1], 0)

    async def test_only_offered_rule_choices_can_be_applied_once(self):
        key = await self.pair(True, True)
        for confirm, live in ((False, False), (True, True)):
            choice = self.option(await self.room(key, "policy"))["token"]
            await self.room(key, "applyPolicy", 409, choice=choice, live=live, confirm=confirm)
        choice = self.option(await self.room(key, "policy"))["token"]
        await self.room(key, "policy")
        await self.room(key, "applyPolicy", 409, choice=choice, live=False, confirm=True)
        policy = await self.room(key, "policy")
        change = dict(choice=self.option(policy)["token"], live=False, confirm=True)
        before = self.r.mod.rules.get(91)[0]
        updated = await self.room(key, "applyPolicy", **change)
        self.assertTrue(self.option(updated)["current"])
        self.assertFalse(updated["live"])
        self.assertEqual(self.r.mod.rules.get(91), (dict(before, links_action="warn"), 1))
        self.assertEqual(self.r.mod.rules.get(92)[1], 0)
        await self.room(key, "applyPolicy", 409, **change)
        self.assertFalse(self.r.mod.live)

    async def test_custom_limit_preview_is_scoped_and_save_requires_latest_offer(self):
        from room_rules import LIMITS
        from rules import RULE_BOUNDS

        read_only = await self.pair(True)
        await self.room(read_only, "previewLimit", 403, choice="wait_minutes", value=17)
        key = await self.pair(True, True)
        policy = await self.room(key, "policy")
        limits = {row["label"]: row["limit"] for row in policy["rules"] if "limit" in row}
        self.assertEqual(len(limits), len(LIMITS))
        for name, (title, _, unit) in LIMITS.items():
            offered = limits[title]
            self.assertEqual((offered["low"], offered["high"]), RULE_BOUNDS[name])
            self.assertEqual(offered["unit"], unit)
            self.assertNotEqual(offered["token"], name)
            for value in RULE_BOUNDS[name]:
                preview = await self.room(key, "previewLimit", choice=offered["token"], value=value)
                self.assertEqual(preview["source"], offered["token"])
                self.assertFalse(preview["live"])
                self.assertTrue(preview["option"]["hint"])
        ticket = limits["Wait before posting"]["token"]
        await self.room(key, "previewLimit", 400, choice=ticket, value=17, gid=92)
        before = self.r.mod.rules.get(91)[0]
        first = await self.room(key, "previewLimit", choice=ticket, value=13)
        second = await self.room(key, "previewLimit", choice=ticket, value=17)
        self.assertEqual(second["option"]["label"], "17 min")
        self.assertTrue(first["option"]["token"] and second["option"]["token"])
        self.assertEqual(self.r.mod.rules.get(91), (before, 0))
        await self.room(key, "applyPolicy", 409, choice=first["option"]["token"], confirm=True, live=False)
        self.assertEqual(self.r.mod.rules.get(91), (before, 0))
        policy = await self.room(key, "policy")
        ticket = next(r["limit"]["token"] for r in policy["rules"] if r["label"] == "Wait before posting")
        preview = await self.room(key, "previewLimit", choice=ticket, value=17)
        change = dict(choice=preview["option"]["token"], confirm=True, live=False)
        await self.room(key, "applyPolicy", 400, value=30, **change)
        await self.room(key, "applyPolicy", **change)
        await self.room(key, "applyPolicy", 409, **change)
        # A posting wait replaces the legacy newcomer filter during validation.
        self.assertEqual(self.r.mod.rules.get(91), (dict(before, wait_minutes=17, new_action="off"), 1))
        self.assertEqual(self.r.mod.rules.get(92)[1], 0)
        self.assertFalse(self.r.mod.live)

    async def test_custom_limit_rejects_wrong_type_range_role_and_stale_state(self):
        key = await self.pair(True, True)

        async def ticket():
            policy = await self.room(key, "policy")
            return next(r["limit"]["token"] for r in policy["rules"] if r["label"] == "Cooldown")

        for invalid in (False, 45.0, "45", {}, -1, 29, 3601):
            await self.room(key, "previewLimit", 409, choice=await ticket(), value=invalid)
        await self.room(key, "applyPolicy", 409, choice=await ticket(), confirm=True, live=False)
        old = await ticket()
        await self.room(key, "policy")
        await self.room(key, "previewLimit", 409, choice=old, value=47)
        old = await ticket()
        self.r.mod.rules.save(91, dict(links_action="warn"), 0)
        await self.room(key, "previewLimit", 409, choice=old, value=47)
        old = await ticket()
        self.r.mod.api.api_list_members.return_value[0]["memberRole"] = "moderator"
        await self.room(key, "previewLimit", 403, choice=old, value=47)
        self.assertEqual(self.r.mod.rules.get(91)[1], 1)

    async def test_custom_wait_checks_bot_role_and_live_session(self):
        key = await self.pair(True, True)
        mod = self.r.mod
        bot = mod.api.api_get_chat.return_value["chatInfo"]["groupInfo"]["membership"]

        async def preview():
            policy = await self.room(key, "policy")
            ticket = next(r["limit"]["token"] for r in policy["rules"] if r["label"] == "Wait before posting")
            return (await self.room(key, "previewLimit", choice=ticket, value=17))["option"]

        bot["memberRole"] = "moderator"
        denied = await preview()
        self.assertFalse(denied["token"])
        self.assertIn("Admin", denied["hint"])
        bot["memberRole"] = "admin"
        mod.arm(91)
        offer = await preview()
        self.assertTrue(offer["token"])
        mod.arm(91)
        await self.room(key, "applyPolicy", 409, choice=offer["token"], confirm=True, live=True)
        self.assertEqual(mod.rules.get(91)[1], 0)
        offer = await preview()
        updated = await self.room(key, "applyPolicy", choice=offer["token"], confirm=True, live=True)
        self.assertTrue(updated["live"])
        self.assertEqual(mod.rules.get(91)[0]["wait_minutes"], 17)

    async def test_scoped_escalation_edits_keep_other_steps_and_counts(self):
        key = await self.pair(True, True)
        mod = self.r.mod
        mod.rules.save(91, dict(escalate=True, links_action="warn", escalation_mode="per_rule",
                                escalation_custom={"flood": ["warn", "strike", "repeat"]}), 0)
        policy = await self.room(key, "policy")

        def choice(rule, field, label):
            row = next(r for r in policy["steps"] if r["subject"] == rule and r["label"] == field)
            return next(c["token"] for c in row["choices"] if c["label"] == label)

        async def update(token):
            self.assertTrue(token)
            return await self.room(key, "applyPolicy", choice=token, confirm=True, live=False)

        self.assertEqual({r["subject"] for r in policy["steps"]}, {"", "All links", "Identical links"})
        old = choice("", "Second offense", "Private strike")
        policy = await update(choice("All links", "Count toward escalation", "On"))
        await self.room(key, "applyPolicy", 409, choice=old, confirm=True, live=False)
        policy = await self.room(key, "policy")
        policy = await update(choice("All links", "Steps", "Custom"))
        policy = await update(choice("All links", "Second offense", "Block for 1 day"))
        policy = await update(choice("", "First offense", "Private strike"))
        policy = await update(choice("Identical links", "Count toward escalation", "Off"))
        policy = await update(self.option(policy, "Count offenses", "Shared")["token"])
        self.assertFalse(any(r["subject"] and r["label"] == "Steps" for r in policy["steps"]))
        config, revision = mod.rules.get(91)
        self.assertEqual(revision, 7)
        self.assertEqual(config["escalation_steps"], ["strike", "ban_3600", "repeat"])
        self.assertEqual(config["escalation_custom"], {"flood": ["warn", "strike", "repeat"],
                                                    "links": ["warn", "ban_86400", "repeat"]})
        self.assertEqual(config["escalation_warn"], ["links"])
        self.assertEqual(config["escalation_skip"], ["flood"])
        policy = await update(self.option(policy, "Count offenses", "Per rule")["token"])
        policy = await update(choice("All links", "Steps", "Group defaults"))
        self.assertEqual(mod.rules.get(91)[0]["escalation_custom"], {"flood": ["warn", "strike", "repeat"]})
        self.assertEqual(mod.rules.get(92)[1], 0)
        self.assertFalse(mod.live)

    async def test_escalation_removal_needs_admin_and_explicit_confirmation(self):
        key = await self.pair(True, True)
        mod = self.r.mod
        mod.rules.save(91, dict(escalate=True), 0)
        bot = mod.api.api_get_chat.return_value["chatInfo"]["groupInfo"]["membership"]
        bot["memberRole"] = "moderator"
        policy = await self.room(key, "policy")
        def removal():
            step = next(r for r in policy["steps"] if r["label"] == "Third and later")
            return next(c for c in step["choices"] if c["label"] == "Remove member")
        self.assertFalse(removal()["token"])
        self.assertIn("Admin", removal()["hint"])
        bot["memberRole"] = "admin"
        policy = await self.room(key, "policy")
        self.assertTrue(removal()["token"])
        await self.room(key, "applyPolicy", 409, choice=removal()["token"], live=False, confirm=False)
        self.assertEqual(mod.rules.get(91)[1], 1)
        policy = await self.room(key, "policy")
        await self.room(key, "applyPolicy", choice=removal()["token"], live=False, confirm=True)
        self.assertEqual(mod.rules.get(91)[0]["escalation_steps"], ["warn", "ban_3600", "kick"])

    async def test_rule_review_expires_on_revision_role_and_live_window(self):
        key = await self.pair(True, True)
        mod = self.r.mod
        change = dict(live=False, confirm=True)
        choice = self.option(await self.room(key, "policy"))["token"]
        mod.rules.save(91, {"words": ["private example"]}, 0)
        await self.room(key, "applyPolicy", 409, choice=choice, **change)
        bot = mod.api.api_get_chat.return_value["chatInfo"]["groupInfo"]["membership"]
        bot["memberRole"] = "moderator"
        policy = await self.room(key, "policy")
        self.assertNotIn("private example", str(policy))
        self.assertFalse(self.option(policy, "Wait before posting", "10 min")["token"])
        bot["memberRole"] = "admin"
        await self.room(key, "applyPolicy", 409, choice=self.option(policy)["token"], **change)
        mod.arm(91)
        choice = self.option(await self.room(key, "policy"))["token"]
        mod.arm(91)
        await self.room(key, "applyPolicy", 409, choice=choice, live=True, confirm=True)
        choice = self.option(await self.room(key, "policy"))["token"]
        updated = await self.room(key, "applyPolicy", choice=choice, live=True, confirm=True)
        self.assertTrue(updated["live"])
        self.assertTrue(self.option(updated)["current"])
        self.assertEqual(mod.rules.get(91)[0]["words"], ["private example"])
        self.assertEqual(mod.rules.get(91)[1], 2)

    async def test_inbox_only_and_no_admin_fallback(self):
        key = await self.pair()
        data = await self.room(key)
        self.assertEqual(set(data), {"cases", "live", "review", "fullDelete", "more"})
        self.assertEqual([c["body"] for c in data["cases"]], ["Review this"])
        self.assertFalse(data["cases"][0]["keep"])
        await self.room(key, "inbox", 400, gid=92)
        await self.room(key, "keep", 403, id=1, version=1, confirm=True)
        await self.room(key, "enable", 403, id=91)
        async with self.client.get(self.url+"/api/state",
                                   headers={"Authorization": "Vena-Room "+key}) as resp:
            self.assertEqual(resp.status, 403)
        async with self.client.post(self.url+"/api/room", json={"op": "inbox"},
                                    headers={"X-Rook": self.r.token}) as resp:
            self.assertEqual(resp.status, 401)
        await self.room(key, "inbox", 403, member="test-91-9")
        await self.admin("revokeRoom", confirm=True)
        await self.room(key, expected=401)

    async def test_scope_revision_and_live(self):
        key = await self.pair(True)
        post, = (await self.room(key))["cases"]
        self.assertTrue(post["keep"])
        self.assertFalse(post["remove"])
        change = dict(id=1, version=1, confirm=True, fullDelete=False)
        await self.room(key, "remove", 409, **change)
        self.r.mod.api.api_delete_member_chat_item.assert_not_called()
        await self.room(key, "keep", 409, **dict(change, id=2))
        await self.room(key, "keep", 409, **dict(change, version=2))
        await self.room(key, "keep", 409, **dict(change, confirm=False))
        self.assertTrue((await self.room(key, "keep", **change))["handled"])
        self.assertEqual((await self.room(key))["cases"], [])
        self.assertEqual(self.r.mod.inbox.get(2)["status"], "pending")
        await self.room(key, "keep", 409, **change)

    async def test_live_removal_uses_guard_checks(self):
        key = await self.pair(True)
        self.r.mod.arm(91)
        self.r.mod.remove = AsyncMock()
        post, = (await self.room(key))["cases"]
        self.assertTrue(post["remove"])
        change = dict(id=1, version=1, confirm=True, fullDelete=False)
        await self.room(key, "remove", 409, **dict(change, fullDelete=True))
        await self.room(key, "remove", 409, **dict(change, id=2))
        with patch("moderation.time.time", return_value=self.r.mod.live[91]):
            self.r.mod.arm(91)
        await self.room(key, "remove", 409, **change)
        await self.room(key)
        self.r.mod.remove.assert_not_awaited()
        await self.room(key, "remove", **change)
        self.r.mod.remove.assert_awaited_once_with(1, expected_delete=False)

    async def test_limits_and_role_changes(self):
        key = await self.pair()
        for n in range(33):
            self.r.mod.inbox.add({"groupId": 91, "localDisplayName": "Studio"}, member(91, 9, "member"), str(n),
                                 [n+30], "link", "test", time.time())
        first = await self.room(key)
        second = await self.room(key, before=int(first["cases"][-1]["id"]))
        self.assertTrue(first["more"])
        self.assertFalse(second["more"])
        self.assertEqual(len({c["id"] for c in first["cases"]+second["cases"]}), 34)
        self.r.mod.api.api_list_members.return_value[0]["memberRole"] = "member"
        await self.room(key, expected=403)
        await self.room(key, expected=401)

    async def test_replacement_expiry_and_changed_identity(self):
        key = await self.pair()
        replacement = await self.pair()
        await self.room(key, expected=401)
        self.grants.sessions[replacement].expires = time.monotonic() - 1
        await self.room(replacement, expected=401)
        key = await self.pair()
        self.r.mod.api.api_get_chat.return_value["chatInfo"]["groupInfo"]["membership"]["memberId"] = "new"
        await self.room(key, expected=403)
        key = (await self.admin())["code"]
        self.grants.codes[key].expires = time.monotonic()-1
        await self.room(key, "pair", 401)
        key = (await self.admin())["code"]
        self.r.token = "rotated"
        await self.room(key, "pair", 401)

    @skipUnless(shutil.which("openssl"), "Needs a temporary TLS test certificate")
    async def test_https_native_grant_and_port_separation(self):
        remote = socket.socket()
        remote.bind(("127.0.0.1", 0))
        self.access.origin = origin = f"https://127.0.0.1:{remote.getsockname()[1]}"
        cert, key = self.folder / "cert.pem", self.folder / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-days", "1", "-subj", "/CN=127.0.0.1", "-addext",
                        "subjectAltName=IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)],
                       capture_output=True, check=True)
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(cert, key)
        tls = ssl.create_default_context(cafile=str(cert))
        await web.SockSite(self.runner, remote, ssl_context=server).start()
        code = (await self.admin(remote=True))["code"]
        await self.room(code, "pair", 401)
        async with self.client.post(origin+"/api/room", ssl=tls, json={"op":"pair"},
                                    headers={"Authorization": "Vena-Room "+code}) as resp:
            self.assertEqual(resp.status, 200)
            self.assertNotIn("Set-Cookie", resp.headers)
            session = (await resp.json())["session"]
        await self.room(session, expected=401)
        headers = {"Authorization": "Vena-Room "+session}
        async with self.client.post(origin+"/api/room", ssl=tls, headers=headers,
                                    json=dict(op="inbox",member="test-91-8")) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(len((await resp.json())["cases"]), 1)
        async with self.client.get(origin+"/api/state", ssl=tls, headers=headers) as resp:
            self.assertEqual(resp.status, 403)
