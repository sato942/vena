# SPDX-License-Identifier: AGPL-3.0-only
"""Group isolation and actions using an in-memory demo or fake SimpleX transport."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import AsyncMock

from app import Rook
from group_control import demo_group
from members import identity
from moderation import ReviewError


class DeskTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s=Rook(Path(folder.name),demo=False)
        self.addAsyncCleanup(self.s.close)
        self.s.mode,self.s.uid="preview",1
        self.api=self.s.mod.api=AsyncMock()
        self.info=demo_group(9,"North")
        self.m=dict(groupId=9,groupMemberId=55,memberId="alpha",localDisplayName="River",
                    memberStatus="connected",memberRole="member",memberProfile={})
        self.api.api_list_groups.return_value=[self.info]
        self.api.api_list_contacts.return_value=[]
        self.api.api_list_members.return_value=[self.m]
        self.chat=dict(type="group",groupInfo=self.info)
        self.api.api_get_chat.return_value=dict(chatInfo=self.chat)
        self.post=self.s.desk.fake_item(self.info,self.m,7,"Test")
        await self.s.refresh()

    async def apply(self,action,**req):
        return await self.s.action(dict(op="deskApply",id=9,confirm=True,action=action,**req))

    async def read(self,view,**req):
        return await self.s.action(dict(op="deskRead",id=9,view=view,**req))

    def item_response(self,post):
        entry=dict(chatInfo=self.chat,chatItem=post)
        return dict(type="chatItemInfo",chatItem=entry,chatItemInfo=dict(itemVersions=[]))

    async def test_preview_rejects_every_write_before_api(self):
        self.api.reset_mock()
        for action in ("moderate","archive","batchKick","batchRole","batchBlock","batchUnblock",
                       "approve","kick","cleanup","read","unread","reply","list","verify","sync","switch","abort"):
            with self.subTest(action=action),self.assertRaisesRegex(ReviewError,"Preview"):
                await self.apply(action)
        self.assertFalse(self.api.mock_calls)

    async def test_stale_message_and_cross_group_scope(self):
        self.s.mod.arm(9)
        self.api.send_chat_cmd.return_value=self.item_response(self.post)
        row=await self.read("item",item=7)
        self.post["content"]["msgContent"]["text"]="Edited"
        with self.assertRaises(ReviewError):
            await self.apply("moderate",selection=[row])
        self.api.api_delete_member_chat_item.assert_not_awaited()
        for info in (dict(self.chat,groupChatScope=dict(type="memberSupport")),
                     dict(self.chat,groupInfo=demo_group(5,"Other"))):
            response=deepcopy(self.item_response(self.post))
            response["chatItem"]["chatInfo"]=info
            self.api.send_chat_cmd.return_value=response
            with self.assertRaises(ReviewError):
                await self.read("item",item=7)

    async def test_eligible_staff_posts_require_typed_confirmation(self):
        self.m["memberRole"]="moderator"
        self.s.mod.arm(9)
        entry=self.item_response(self.post)
        self.api.send_chat_cmd.return_value=entry
        row=await self.read("item",item=7)
        with self.assertRaisesRegex(ReviewError,"REMOVE"):
            await self.apply("moderate",selection=[row])
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":entry["chatItem"]}]
        await self.apply("moderate",selection=[row],typed="REMOVE")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(9,[7])

    async def test_archive_targets_report_and_never_original(self):
        self.s.mod.arm(9)
        report=self.s.desk.fake_item(self.info,self.m,8,"Please check",kind="report")
        report["quotedItem"]={"itemId":7,"content":self.post["content"]["msgContent"]}
        entry=self.item_response(report)
        self.api.send_chat_cmd.return_value=entry
        row=await self.read("item",item=8)
        self.api.send_chat_cmd.side_effect=[entry,dict(type="chatItemsDeleted",
            chatItemDeletions=[dict(deletedChatItem=entry["chatItem"])])]
        await self.apply("archive",selection=[row],scope="staff")
        self.api.send_chat_cmd.assert_awaited_with("/_delete reports #9 8 broadcast")
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_private_support_cannot_fall_back_to_group(self):
        self.m["memberStatus"]="pending_review"
        who=dict(mid=55,status="pending_review",identity=identity(self.m))
        self.api.send_chat_cmd.return_value=dict(type="apiChat",chat=dict(chatInfo=self.chat,chatItems=[]))
        with self.assertRaises(ReviewError):
            await self.read("thread",**who)
        self.s.mod.arm(9)
        scope=dict(type="memberSupport",groupMember_=self.m)
        self.api.api_send_text_message.return_value=[dict(chatInfo=dict(self.chat,groupChatScope=scope))]
        await self.apply("reply",text="Hi",**who)
        self.api.api_send_text_message.assert_awaited_once_with(
            dict(chatType="group",chatId=9,chatScope=dict(type="memberSupport",groupMemberId_=55)),"Hi")

    async def test_direct_contact_bound_to_profile_and_direction(self):
        self.m.update(memberContactId=88,activeConn={"connStatus":{"type":"ready"}})
        self.api.api_list_contacts.return_value=[dict(contactId=88,activeConn=self.m["activeConn"])]
        self.s.mod.arm(9)
        who=dict(mid=55,status="connected",identity=identity(self.m),direct=True)
        self.assertEqual((await self.read("profile",**who))["connection"],"ready")
        await self.apply("reply",text="Private",**who)
        self.api.api_send_text_message.assert_awaited_once_with(["direct",88],"Private")
        self.m["activeConn"]["connStatus"]["type"]="requested"
        with self.assertRaises(ReviewError):
            await self.apply("reply",text="Not ready",**who)

    async def test_demotion_and_reused_membership_id(self):
        self.s.mod.arm(9)
        person=(await self.read("batch"))["rows"][0]
        self.m["memberId"]="different"
        with self.assertRaises(ReviewError):
            await self.apply("batchBlock",selection=[person])
        self.info["membership"]["memberRole"]="member"
        with self.assertRaises(ReviewError):
            await self.apply("batchBlock",selection=[person])
        self.assertNotIn(9,self.s.mod.live)
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_unavailable_controls_and_large_groups(self):
        self.s.mod.arm(9)
        for feature in ("reports", "support"):
            self.info["fullGroupPreferences"].pop(feature)
        self.api.api_list_members.return_value=[dict(self.m,groupMemberId=i,memberId=str(i)) for i in range(1,22)]
        for section,changes in (("local",dict(receipts="on")),("permissions",dict(reports=False)),
                                ("permissions",dict(support=False)),("advanced",dict(comments=120))):
            snap=await self.s.control.snapshot(self.info,section)
            with self.assertRaises(ReviewError):
                await self.s.action(dict(op="groupApply",id=9,section=section,action=section,confirm=True,
                                         revision=snap["revision"],changes=changes))
        self.api.api_update_group_profile.assert_not_awaited()
        self.api.send_chat_cmd.assert_not_awaited()

    async def test_partial_removal_and_approval_in_demo(self):
        s=Rook(self.s.folder,demo_only=True)
        self.addAsyncCleanup(s.close)
        s.mod.inbox.reconcile(1,[120])
        self.assertEqual(next(r for r in s.state()["cases"] if r["author"]=="Felix")["copies"],3)
        user=(await s.desk.read(1,dict(view="requests")))["rows"][0]
        await s.desk.apply(1,dict(action="approve",confirm=True,role="observer",mid=user["id"],
                                  identity=user["key"],status=user["status"]))
        self.assertFalse((await s.desk.read(1,dict(view="requests")))["rows"])
        self.assertTrue((await s.desk.read(2,dict(view="requests")))["rows"])
