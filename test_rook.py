# SPDX-License-Identifier: AGPL-3.0-only
"""Offline exercises for Rook. No SimpleX account or network connection is used."""
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import Rook
from moderation import ReviewError


def message(i, text="Try https://store.example/deal", *, gid=12, mid=31, role="member", age=0):
    member = {"groupId": gid, "groupMemberId": mid, "memberRole": role, "localDisplayName": f"Member {mid}"}
    group = {"groupId": gid, "membership": {"memberRole": "moderator", "memberStatus": "connected"},
             "localDisplayName": "Test group"}
    return {"chatInfo": {"type": "group", "groupInfo": group},
            "chatItem": {
                "meta": {"itemId": i, "itemTs": datetime.fromtimestamp(time.time()-age, timezone.utc).isoformat()},
                "chatDir": {"type": "groupRcv", "groupMember": member},
                "content": {"type": "rcvMsgContent", "msgContent": {"type": "text", "text": text}},
            }}


class Moderation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.rook = Rook(Path(folder.name), demo=False)
        self.addAsyncCleanup(self.rook.close)
        self.mod = self.rook.mod
        self.api = self.mod.api = AsyncMock()
        self.records = {}

        async def chat(kind, gid, count):
            self.assertEqual((kind, gid), ("group", 12))
            return {"chatInfo": next(iter(self.records.values()))["chatInfo"],
                    "chatItems": [a["chatItem"] for a in self.records.values()]}

        async def delete(gid, ids):
            return [{"deletedChatItem": self.records[i]} for i in ids]

        self.api.api_get_chat.side_effect = chat
        self.api.api_list_members.return_value = [message(1)["chatItem"]["chatDir"]["groupMember"]]
        self.api.api_delete_member_chat_item.side_effect = delete

    async def test_network_read_masks_credentials_checks_uid_and_skips_deleted(self):
        self.rook.uid = 7
        self.rook.mode = "preview"
        reply = dict(type="userServers", user=dict(userId=7, profile={"secret": "private"}), userServers=[
            dict(smpServers=[
                dict(server="smp://key:private@relay.example,hidden.onion:5303/#/?auth=private", enabled=True,
                     preset=False, deleted=False),
                dict(server="smp://private", enabled=False, deleted=False),
                dict(server="smp://key@private.example", enabled=True, deleted=True)],
                 xftpServers=[], chatRelays=[]),
            dict(operator=dict(enabled=False, tradeName="private"), smpServers=[],
                 xftpServers=[dict(server="xftp://key:private@files.example:443", enabled=True, deleted=False)],
                 chatRelays=[dict(address="https://channels.example/private?private", enabled=True, deleted=False),
                             dict(address="https://private@channels.example", enabled=True, deleted=False)])])
        self.api.send_chat_cmd.return_value = reply
        action = dict(op="guardServers", id=91, userId=91)
        rows = await self.rook.action(action)
        self.api.send_chat_cmd.assert_awaited_once_with("/_servers 7")
        self.assertEqual(rows["smpServers"], [
            dict(host="relay.example", enabled=True, custom=True), dict(host=None, enabled=False, custom=False)])
        self.assertEqual(rows["xftpServers"], [dict(host="files.example", enabled=False, custom=False)])
        self.assertEqual([s["host"] for s in rows["chatRelays"]], ["channels.example", None])
        self.assertNotIn("private", str(rows))
        self.assertNotIn("hidden.onion", str(rows))
        self.assertNotIn("relay.example", str(self.rook.state()))
        reply["user"]["userId"] = 8
        with self.assertRaises(ReviewError):
            await self.rook.action(action)
        reply["user"]["userId"] = 7
        reply["userServers"][0]["smpServers"][0]["enabled"] = "false"
        with self.assertRaises(ReviewError):
            await self.rook.action(action)

    async def test_network_requires_connected_guard_and_hides_sdk_failures(self):
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(op="guardServers"))
        self.api.send_chat_cmd.assert_not_awaited()
        self.rook.uid = 1
        self.rook.mode = "preview"
        self.api.send_chat_cmd.side_effect = RuntimeError("smp://private@relay.example")
        with self.assertRaises(ReviewError) as error:
            await self.rook.action(dict(op="guardServers"))
        self.assertNotIn("private", str(error.exception))

    async def feed(self, *entries):
        self.records.update({e["chatItem"]["meta"]["itemId"]: e for e in entries})
        await self.rook.event({"type": "newChatItems", "chatItems": entries})

    def enable(self):
        # Ensure fixture messages follow activation even on coarse Windows clocks.
        with patch("moderation.time.time", return_value=time.time() - 1):
            self.mod.arm(12)

    async def test_default_preview_and_no_retroactive_delete(self):
        await self.feed(*(message(i) for i in range(1, 5)))
        row, = self.mod.inbox.list()
        self.assertEqual((row["status"], row["copies"]), ("pending", 4))
        with self.assertRaises(ReviewError):
            await self.mod.remove(row["id"])
        self.enable()
        await self.feed(message(5))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_send_text_message.assert_not_awaited()

    async def test_live_burst_requires_distinct_items_and_acknowledgment(self):
        self.enable()
        await self.feed(message(1), message(2), message(2), message(3))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        await self.feed(message(4))
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1, 2, 3, 4])
        self.assertEqual(self.mod.inbox.list()[0]["status"], "automatic")
        await self.feed(message(4))
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 1)

    async def test_group_sender_scope_and_time(self):
        self.enable()
        await self.feed(message(1), message(2), message(3), message(4, mid=41), message(5, age=45))
        await self.feed(*(message(i, gid=23) for i in range(6, 10)))
        await self.feed(*(message(i, role="admin") for i in range(10, 14)))
        dm = message(14)
        dm["chatInfo"] = {"type": "direct"}
        support = message(15)
        support["chatInfo"]["groupChatScope"] = {"type": "memberSupport"}
        await self.feed(dm, support)
        self.api.api_delete_member_chat_item.assert_not_awaited()
        row, = self.mod.inbox.list()
        self.assertEqual(row["gid"], 23)

    async def test_report_is_review_only_and_manual_target_is_original(self):
        self.enable()
        self.mod.recipient = 101
        original = message(12, "Please stay on topic")
        report = message(95, mid=44)
        item = report["chatItem"]
        item["content"]["msgContent"] = {"type": "report", "reason": "community", "text": "Off topic"}
        item["quotedItem"] = {"itemId": 12, "chatDir": original["chatItem"]["chatDir"],
                              "content": original["chatItem"]["content"]["msgContent"]}
        await self.feed(original, report)
        row, = self.mod.inbox.list()
        self.assertEqual(row["author"], "Member 31")
        self.api.api_delete_member_chat_item.assert_not_awaited()
        dest, notice = self.api.api_send_text_message.await_args.args
        self.assertEqual(dest, ["direct", 101])
        self.assertNotIn("topic", notice)
        await self.mod.remove(row["id"])
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [12])

    async def test_changed_target_and_role_fail_closed(self):
        self.enable()
        post = message(1, "Claim your prize https://gifts.example")
        await self.feed(post)
        row, = self.mod.inbox.list()
        post["chatItem"]["meta"]["itemEdited"] = True
        with self.assertRaises(ReviewError):
            await self.mod.remove(row["id"])
        post["chatInfo"]["groupInfo"]["membership"]["memberRole"] = "member"
        with self.assertRaises(ReviewError):
            await self.mod.remove(row["id"])
        self.assertFalse(self.mod.live)
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_partial_acknowledgment_returns_to_review(self):
        self.enable()
        self.api.api_delete_member_chat_item.side_effect = None
        self.api.api_delete_member_chat_item.return_value = []
        await self.feed(*(message(i) for i in range(1, 5)))
        row, = self.mod.inbox.list()
        self.assertEqual(row["status"], "pending")
        self.assertTrue(row["error"])

    async def test_old_confirmation_does_not_remove_more_than_displayed(self):
        await self.feed(*(message(i) for i in range(1, 5)))
        old, = self.mod.inbox.list()
        await self.feed(message(5))
        self.enable()
        with self.assertRaisesRegex(ReviewError, "review changed"):
            await self.rook.action({"id": old["id"], "op": "remove", "confirm": True, "version": old["revision"]})
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_no_link_and_unknown_reports_cannot_auto_delete(self):
        self.enable()
        await self.feed(*(message(i, "This is the same sentence repeated.") for i in range(1, 5)))
        report = message(8)
        report["chatItem"]["content"]["msgContent"] = {"type": "report", "reason": "other"}
        await self.feed(report)
        self.api.api_delete_member_chat_item.assert_not_awaited()
        row = next(r for r in self.mod.inbox.list() if r["kind"] == "report")
        with self.assertRaises(ReviewError):
            await self.mod.remove(row["id"])

    async def test_protected_during_preview_and_after_restart(self):
        self.enable()
        await self.feed(message(1, "Claim your prize https://gifts.example"))
        other = Rook(self.rook.folder, demo=False)
        try:
            self.assertFalse(other.mod.live)
            self.assertIsNone(other.mod.recipient)
            self.assertEqual(other.mod.inbox.list()[0]["kind"], "link")
        finally:
            await other.close()


if __name__ == "__main__":
    unittest.main()
