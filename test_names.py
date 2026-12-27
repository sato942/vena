# SPDX-License-Identifier: AGPL-3.0-only
"""Offline group events and roster checks. All SimpleX operations are simulated."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import Rook
from rules import ReviewError, validate
from test_rook import message


def member(mid, name, role="member"):
    return dict(groupId=12, groupMemberId=mid, memberId=f"person-{mid}", memberRole=role,
                localDisplayName=f"Alias {mid}", memberProfile={"displayName": name},
                memberStatus="connected", blockedByAdmin=False)


class NameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Rook(Path(tmp.name), demo=False)
        self.addAsyncCleanup(self.s.close)
        self.s.mode = "preview"
        self.mod = self.s.mod
        self.api = self.mod.api = AsyncMock()
        self.own = member(1, "Rook", "moderator")
        self.group = dict(groupId=12, localDisplayName="Workshop", membership=self.own)
        self.staff = member(2, "Tavros", "admin")
        self.person = member(31, "Tavros")
        self.people = [self.staff, self.person]
        self.api.api_list_groups.return_value = [self.group]
        self.api.api_list_contacts.return_value = []
        self.api.api_list_members.return_value = self.people
        self.api.api_get_chat.return_value = dict(chatInfo=dict(type="group", groupInfo=self.group), chatItems=[])
        self.api.api_send_messages.return_value = [message(1)]
        self.api.api_remove_members.return_value = [self.person]

        async def block(gid, mids, flag):
            self.person["blockedByAdmin"] = flag
        self.api.api_block_members_for_all.side_effect = block
        await self.s.refresh()

    def pending(self):
        self.assertFalse(self.s.names.errors)
        return [r for r in self.mod.inbox.list() if r["status"] == "pending"]

    def silent(self):
        for call in ("api_block_members_for_all", "api_send_messages", "api_remove_members",
                     "api_delete_member_chat_item"):
            getattr(self.api, call).assert_not_awaited()

    async def save(self, **changes):
        config, revision = self.mod.rules.get(12)
        await self.s.action(dict(op="rules", id=12, config={**config, **changes}, revision=revision,
                                 confirm=12 in self.mod.live))

    async def join(self):
        await self.s.event(dict(type="joinedGroupMember", groupInfo=self.group, member=self.person))

    async def rename(self, name):
        before = self.person.copy()
        self.person["memberProfile"] = dict(displayName=name)
        await self.s.event(dict(type="groupMemberUpdated", groupInfo=self.group,
                                fromMember=before, toMember=self.person))

    async def item(self, name, age=0, kind="memberProfileUpdated"):
        entry = message(3, age=age)
        item = entry["chatItem"]
        item["chatDir"]["groupMember"] = self.person
        change = dict(type=kind, groupMemberId=31, profile=dict(displayName=name)) if kind != "memberProfileUpdated" else dict(
            type=kind, fromProfile=dict(displayName="Before"), toProfile=dict(displayName=name))
        item["content"] = dict(type="rcvGroupEvent", rcvGroupEvent=change)
        await self.s.event(dict(type="newChatItems", chatItems=[entry]))

    async def decision(self, row, action):
        await self.s.action(dict(op="nameDecision", id=row["id"], version=row["revision"],
                                 confirm=True, action=action))

    async def test_name_samples_and_spelling(self):
        await self.save(reserved_names=[" Ann ", "Ann", "Support"])
        self.assertEqual(self.s.names.config(12)["reserved_names"], ["Ann", "Support"])
        for name, result in [("Rook", "Block posting in Live"), ("Tavros", "Block posting in Live"),
                             ("Ann", "Block posting in Live"), ("Joanne", "Allow"), ("Alias 2", "Allow"),
                             ("TAVROS", "Review"), ("Tаvros", "Review"), ("Tavr0s", "Review"),
                             ("T a v r o s", "Review"), ("Tavros Support", "Review"),
                             ("Ta\u200bvros", "Review"), ("Ｔａｖｒｏｓ", "Review")]:
            reply = await self.s.action(dict(op="simulate", id=12, kind="name", text=name))
            self.assertEqual(reply["action"], result, name)
        for invalid in [dict(name_action="remove"), dict(reserved_names=["A\nB"])]:
            with self.assertRaises(ReviewError):
                validate(invalid)
        self.silent()

    async def test_name_modes_and_reasons(self):
        for mode in ("review", "off", "enforce"):
            await self.save(name_disguises=mode, reserved_names=["Ann"])
            async def check(name, expected):
                verdict = await self.s.action(dict(op="simulate", id=12, kind="name", text=name))
                self.assertEqual(verdict["action"], expected, name)
                if expected != "Allow":
                    self.assertIn("Tavros", verdict["reason"])
            await check("Tavros", "Block posting in Live")
            for name in ("T.4.v.r.0.$", "T@vr0$", "T.A.V.R.O.S", "T\u200bavros", "Ｔａｖｒｏｓ"):
                await check(name, {"off":"Allow", "review":"Review", "enforce":"Block posting in Live"}[mode])
            for name in ("Tаvros", "Tɑvros", "Tavros123", "Tavros Official", "TavrosOfficial123",
                         "T.a.v.r.o.s Support", "Tavvvros", "Távros", "ᴛᴀᴠʀᴏꜱ", "T🔥avros"):
                await check(name, "Allow" if mode == "off" else "Review")
            for name in ("Joanne", "Rok", "Book", "Annabelle", "Tavrosville"):
                await check(name, "Allow")
        self.silent()

    async def test_enforcement_is_not_retroactive_and_requires_fresh_match(self):
        await self.rename("T4vr0s")
        original, = self.pending()
        self.assertIn("Tavros", original["body"])
        self.assertIn("Numbers", original["reason"])
        self.mod.arm(12)
        await self.save(name_disguises="enforce")
        await self.join()
        self.assertEqual(self.pending()[0]["id"], original["id"])
        await self.rename("Tavros123")
        await self.rename("Tаvros")
        await self.rename("Tavvvros")
        self.silent()
        await self.rename("T.4.v.r.0.$")
        await self.item("T.4.v.r.0.$")
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        self.assertFalse(self.pending())

    async def test_exception_and_ambiguous_protected_spellings(self):
        await self.save(reserved_names=["T4vros"], name_disguises="enforce")
        await self.rename("T@vr0$")
        row, = self.pending()
        await self.decision(row, "allow")
        self.mod.arm(12)
        await self.join()
        self.assertFalse(self.pending())
        await self.rename("Tavr0s")
        self.assertEqual(self.pending()[0]["kind"], "lookalike")
        self.silent()

    async def test_enforce_uses_selected_name_action(self):
        await self.save(name_action="warn", name_disguises="enforce")
        self.mod.arm(12)
        await self.rename("R00k")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.api.api_remove_members.assert_not_awaited()
        self.assertFalse(self.pending())

    async def start_grace(self, **options):
        self.person["memberProfile"] = dict(displayName="Original")
        await self.save(name_action="off", name_disguises="warn_ban", **options)
        self.mod.arm(12)
        await self.rename("T4vr0s")
        await self.join()
        self.api.api_send_messages.assert_awaited_once()
        return self.s.names.cases()[0]["renameDue"]

    async def tick(self, now):
        with patch("name_protection.time.time", return_value=now):
            await self.s.names.tick()

    async def test_grace_deadline_followed_by_rename(self):
        due = await self.start_grace()
        self.assertIn("10 minutes", str(self.api.api_send_messages.await_args))
        await self.tick(due - 1)
        self.api.api_block_members_for_all.assert_not_awaited()
        await self.tick(due)
        await self.tick(due + 1)
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        self.assertTrue(self.s.members.stats()[0]["renameBlock"])
        await self.rename("Tаvros")
        self.assertTrue(self.person["blockedByAdmin"])
        await self.rename("Avery")
        self.api.api_block_members_for_all.assert_awaited_with(12, [31], False)
        self.assertIsNone(self.s.members.find(12, 31)["until"])
        self.assertFalse(self.pending())

    async def test_early_rename_disarm_and_dismiss_each_stop_the_clock(self):
        due = await self.start_grace(name_grace=300)
        await self.rename("Avery")
        await self.tick(due)
        self.assertFalse(self.mod.rename_waits)
        with patch("name_protection.time.time", return_value=due+1):
            await self.rename("T4vros")
        row, = self.pending()
        self.assertIn((12,31),self.mod.rename_waits)
        await self.s.action(dict(op="keep", id=row["id"], version=row["revision"]))
        self.assertFalse(self.mod.rename_waits)
        with patch("name_protection.time.time", return_value=due+32):
            await self.rename("Tavr0s")
        self.assertTrue(self.mod.rename_waits)
        self.mod.disarm(12)
        self.mod.arm(12)
        await self.tick(due + 3600)
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_deadline_rechecks_current_name_without_event(self):
        due = await self.start_grace()
        self.person["memberProfile"] = dict(displayName="Avery")
        await self.tick(due)
        self.api.api_block_members_for_all.assert_not_awaited()
        self.assertFalse(self.pending())

    async def test_staff_promotion_and_lost_role_stop_scheduled_action(self):
        due = await self.start_grace()
        self.person["memberRole"] = "admin"
        await self.tick(due)
        self.api.api_block_members_for_all.assert_not_awaited()
        self.person["memberRole"] = "member"
        with patch("name_protection.time.time", return_value=due+1):
            await self.rename("R00k")
        self.own["memberRole"] = "member"
        await self.tick(due + 3600)
        self.assertNotIn(12, self.mod.live)
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_suppressed_rename_warning_never_starts_deadline(self):
        due = await self.start_grace()
        await self.rename("Avery")
        await self.rename("R00k")
        row, = self.pending()
        self.assertIn("Warning paused", row["error"])
        self.assertFalse(self.mod.rename_waits)
        await self.tick(due + 1)
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_new_name_cannot_lift_a_timed_or_external_block(self):
        due = await self.start_grace(name_block_for=3600)
        await self.tick(due)
        await self.rename("Avery")
        self.assertTrue(self.person["blockedByAdmin"])
        self.assertFalse(self.s.members.stats()[0]["renameBlock"])
        self.assertEqual(self.s.members.find(12, 31)["until"], due + 3600)
        self.api.api_block_members_for_all.assert_awaited_once()

    async def test_until_renamed_block_survives_restart_but_never_lifts_in_preview(self):
        self.mod.arm(12)
        await self.join()
        self.person["memberProfile"] = dict(displayName="Avery")
        self.mod.disarm(12)
        other = Rook(self.s.folder, demo=False)
        self.addAsyncCleanup(other.close)
        other.mode, other.mod.api = "preview", self.api
        await other.refresh()
        await other.names.refresh()
        self.api.api_block_members_for_all.assert_awaited_once()
        await other.action(dict(op="enable", id=12, revision=0, confirm=True))
        self.api.api_block_members_for_all.assert_awaited_with(12, [31], False)

    async def test_external_block_change_clears_rename_ownership(self):
        self.mod.arm(12)
        await self.join()
        await self.s.event(dict(type="memberBlockedForAll", groupInfo=self.group, member=self.person))
        await self.rename("Avery")
        self.assertTrue(self.person["blockedByAdmin"])
        self.api.api_block_members_for_all.assert_awaited_once()

    async def test_independent_role_and_preview_no_warning(self):
        await self.save(name_action="off", name_disguises="kick")
        with self.assertRaises(ReviewError):
            await self.s.action(dict(op="enable", id=12, revision=1, confirm=True))
        await self.save(name_disguises="warn_ban")
        self.assertFalse(self.pending())
        await self.rename("R00k")
        row, = self.pending()
        self.assertIn("10 min", row["plan"])
        self.assertFalse(self.mod.rename_waits)
        self.silent()

    async def test_ordinary_members_only_and_no_retroactive_actions(self):
        self.people.extend([member(41, "Tavros", "owner"), member(42, "Tavros", "moderator"),
                            dict(member(43, "Tavros"), memberStatus="pending_review"),
                            dict(member(44, "Else"), localDisplayName="Tavros")])
        await self.s.names.refresh()
        row, = self.pending()
        self.assertEqual((row["kind"], row["mid"], row["copies"]), ("reserved", 31, 0))
        for action in ("warn", "ban", "kick"):
            with self.assertRaises(ReviewError):
                await self.decision(row, action)
        await self.s.action(dict(op="enable", id=12, revision=0, confirm=True))
        await self.join()
        await self.save(reserved_names=["Else"])
        self.assertEqual(len(self.pending()), 2)
        self.silent()

    async def test_preview_allow_bound_to_person_name_and_group(self):
        await self.join()
        row, = self.pending()
        await self.decision(row, "allow")
        await self.join()
        self.assertFalse(self.pending())
        permission, = self.s.names.exceptions(12)
        self.assertFalse(self.s.names.exceptions(22))
        with self.assertRaises(ReviewError):
            await self.decision(row, "allow")
        await self.rename("Tavr0s")
        self.assertEqual(self.pending()[0]["kind"], "lookalike")
        await self.rename("Tavros")
        self.assertFalse(self.pending())
        self.person["memberId"] = "other"
        await self.join()
        self.assertEqual(len(self.pending()), 1)
        self.person["memberId"] = "person-31"
        await self.join()
        self.assertFalse(self.pending())
        await self.s.action(dict(op="revokeName", id=12, permission=permission["id"], confirm=True))
        self.assertEqual(len(self.pending()), 1)
        self.silent()

    async def test_exact_join_only_once(self):
        self.mod.arm(12)
        await self.join()
        await self.join()
        await self.item("Tavros", kind="memberAdded")
        self.assertEqual(self.pending(), [])
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        self.assertEqual(self.s.members.find(12, 31)["until"], 0)
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_request_warning_in_both_views_and_staff_rename(self):
        self.person["memberStatus"] = "pending_review"
        queue = await self.s.desk.queue(self.group, "requests")
        self.assertIn("Reserved name", queue["rows"][0]["nameWarning"])
        self.assertEqual((await self.s.control.people(self.group))[1]["nameWarning"],
                         queue["rows"][0]["nameWarning"])
        await self.s.names.refresh()
        self.assertFalse(self.pending())
        self.person["memberStatus"] = "connected"
        await self.join()
        self.assertEqual(len(self.pending()), 1)
        before = self.staff.copy()
        self.staff["memberProfile"] = dict(displayName="Other")
        await self.s.names.renamed(self.group, before, self.staff)
        self.assertFalse(self.pending())
        self.silent()

    async def test_persistent_exception_and_no_duplicate_after_history_expiry(self):
        await self.join()
        await self.decision(self.pending()[0], "allow")
        self.people.append(member(55, "Rook"))
        await self.s.names.refresh()
        self.assertEqual(len(self.pending()), 1)
        self.mod.inbox.db.execute("UPDATE cases SET changed=0")
        self.mod.inbox.prune()
        other = Rook(self.s.folder, demo=False)
        self.addAsyncCleanup(other.close)
        other.mode, other.mod.api = "preview", self.api
        await other.refresh()
        await other.names.refresh()
        self.assertFalse(other.names.errors)
        self.assertEqual(len(other.names.exceptions(12)), 1)
        self.assertEqual(other.names.cases(), [])
        self.silent()

    async def test_live_lookalike_then_rename_and_duplicate_warning(self):
        self.person["memberProfile"] = dict(displayName="Tavr0s")
        await self.save(name_action="warn")
        self.mod.arm(12)
        await self.join()
        self.assertEqual(self.pending()[0]["kind"], "lookalike")
        self.silent()
        await self.rename("Tavros")
        await self.item("Tavros")
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_send_messages.await_args.args[1][0]["mentions"], {"Alias 31": 31})
        self.assertFalse(self.pending())

    async def test_admin_removal_with_messages_kept(self):
        self.person["memberProfile"] = dict(displayName="Other")
        await self.save(name_action="kick")
        req = dict(op="enable", id=12, revision=1, confirm=True)
        with self.assertRaises(ReviewError):
            await self.s.action(req)
        self.silent()
        self.own["memberRole"] = "admin"
        await self.s.action(req)
        # Keep the event clear of ISO timestamp rounding at the Live boundary.
        self.mod.live[12] -= 1
        self.person["memberProfile"] = dict(displayName="Tavros")
        await self.item("Tavros")
        self.api.api_remove_members.assert_awaited_once_with(12, [31], False)
        self.assertFalse(self.pending())

    async def test_stale_or_mismatched_events_do_not_act(self):
        self.mod.arm(12)
        await self.item("Tavros", age=120)
        self.assertEqual(len(self.pending()), 1)
        await self.rename("Another")
        self.person["memberProfile"] = dict(displayName="Rook")
        await self.item("Tavros")
        row, = self.pending()
        self.person["memberRole"] = "admin"
        with self.assertRaises(ReviewError):
            await self.decision(row, "ban")
        await self.s.names.refresh()
        self.assertFalse(self.pending())
        self.silent()

    async def test_role_change_during_enforcement_and_no_blind_retry(self):
        self.mod.arm(12)
        self.api.api_list_members.side_effect = [self.people, [self.staff, dict(self.person, memberRole="owner")],
                                                  self.people]
        await self.join()
        await self.join()
        row, = self.pending()
        self.assertIn("unconfirmed", row["error"])
        self.silent()

    async def test_dismiss_then_rename_and_disable(self):
        await self.join()
        row, = self.pending()
        await self.s.action(dict(op="keep", id=row["id"], version=row["revision"]))
        await self.join()
        self.assertFalse(self.pending())
        await self.rename("TAVROS")
        self.assertEqual(self.mod.inbox.get(row["id"])["status"], "cleared")
        await self.save(lookalikes=False)
        self.assertFalse(self.pending())
        await self.rename("Tavros")
        self.assertEqual(len(self.pending()), 1)
        await self.save(protect_staff=False)
        self.assertFalse(self.pending())
        self.silent()

    async def test_failed_baseline_stays_in_preview(self):
        self.api.api_list_members.side_effect = RuntimeError()
        with self.assertRaises(ReviewError):
            await self.s.action(dict(op="enable", id=12, revision=0, confirm=True))
        self.assertTrue(self.s.names.errors[12])
        self.assertNotIn(12, self.mod.live)
        self.silent()


if __name__ == "__main__":
    unittest.main()
