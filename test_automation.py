# SPDX-License-Identifier: AGPL-3.0-only
"""New automation paths exercised with a temporary profile and a fake SimpleX API."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from app import Rook
from members import identity, mention
from project import SOURCE_OFFER, SOURCE_URL
from rules import ReviewError
from test_rook import message


class Automation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rook=s=Rook(Path(tmp.name),demo=False)
        self.addAsyncCleanup(s.close)
        self.mod=s.mod
        s.mode="preview"
        self.api=a=s.mod.api=AsyncMock()
        self.g=g=message(1)["chatInfo"]["groupInfo"]
        self.m=m=dict(message(1)["chatItem"]["chatDir"]["groupMember"],memberId="stable",
                      memberStatus="connected",blockedByAdmin=False)
        self.chat={"chatInfo":{"type":"group","groupInfo":g},"chatItems":[]}
        a.api_get_chat.return_value=self.chat
        a.api_list_groups.return_value=[g]
        a.api_list_contacts.return_value=[]
        a.api_list_members.return_value=[m]
        a.api_send_text_message.return_value=a.api_send_messages.return_value=[message(1)]
        a.api_remove_members.return_value=[m]

        async def block(gid,mids,flag):
            m["blockedByAdmin"]=flag
        a.api_block_members_for_all.side_effect=block
        await s.refresh()

    async def action(self,op,**kw):
        return await self.rook.action(dict(op=op,id=12,**kw))

    async def feed(self,i,text="spam",**opts):
        post=message(i,text,**opts)
        post["chatInfo"]["groupInfo"]=self.g
        post["chatItem"]["chatDir"]["groupMember"]=dict(self.m)
        self.chat["chatItems"].append(post["chatItem"])
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":post}]
        await self.rook.event(dict(type="newChatItems",chatItems=[post]))

    async def test_replies_are_independent(self):
        data=await self.action("replies")
        rows=data["rows"]+[dict(key="/server",label="Server",reply="Offline",enabled=True)]
        result=await self.action("replyTest",text="/server",rows=rows)
        self.assertEqual(result["text"],"Offline")
        await self.action("replySave",rows=rows,revision=0,active=False)
        self.mod.arm(12)
        await self.feed(1,"/server")
        self.api.api_send_text_message.assert_not_awaited()
        self.mod.disarm(12)
        await self.action("replyOn",active=False,revision=1,confirm=True)
        self.rook.replies.on[12]=time.time()-1
        await self.feed(2,"/server",age=90)
        await self.feed(3,"/server please")
        await self.feed(4,"/SERVER")
        await self.feed(4,"/SERVER")
        self.api.api_send_text_message.assert_awaited_once_with(["group",12],"Offline")
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.assertFalse(self.mod.live)
        with self.assertRaises(ReviewError):
            await self.action("replySave",revision=1,rows=rows,active=False)
        self.rook.reset_inbox()
        self.assertNotIn(12,self.rook.replies.on)
        self.assertEqual(self.rook.replies.config(12)[0][-1]["reply"],"Offline")

    async def test_help_offers_source_without_enabling_messages(self):
        rows = (await self.action("replies"))["rows"]
        help_row = next(r for r in rows if r["key"] == "help")
        result = await self.action("replyTest", text="/help", rows=rows)
        self.assertIn("/help", result["text"])
        self.assertIn(SOURCE_OFFER, result["text"])
        self.assertEqual(self.rook.state()["sourceUrl"], SOURCE_URL)
        help_row["reply"] = "See the group rules."
        custom = await self.action("replyTest", text="/HELP", rows=rows)
        self.assertEqual(custom["text"], "See the group rules.\n\n" + SOURCE_OFFER)
        help_row["reply"] = custom["text"]
        self.assertEqual(await self.action("replyTest", text="/help", rows=rows), custom)
        help_row["enabled"] = False
        self.assertEqual(await self.action("replyTest", text="/help", rows=rows), {"text": ""})
        self.api.api_send_text_message.assert_not_awaited()
        self.assertFalse(self.rook.replies.on or self.mod.live)

    async def test_enabled_help_uses_same_offer_as_preview(self):
        rows = (await self.action("replies"))["rows"]
        expected = await self.action("replyTest", text="/help", rows=rows)
        await self.action("replyOn", active=False, revision=0, confirm=True)
        self.rook.replies.on[12] = time.time() - 1
        await self.feed(1, "/help")
        self.api.api_send_text_message.assert_awaited_once_with(["group", 12], expected["text"])
        self.assertIn(SOURCE_URL, expected["text"])
        self.assertFalse(self.mod.live)

    async def test_reply_limits_and_scope(self):
        data=await self.action("replies")
        with self.assertRaises(ReviewError):
            await self.action("replySave",rows=data["rows"]*2,revision=0,active=False)
        await self.action("replyOn",revision=0,active=False,confirm=True)
        for prop in ("itemLive","itemEdited","forwardedByMember","itemForwarded"):
            post=message(12,"/help")
            post["chatItem"]["meta"][prop]=True
            await self.rook.replies.handle(post)
        post=message(13,"/help")
        post["chatInfo"]["groupChatScope"]={"type":"support"}
        await self.rook.replies.handle(post)
        self.api.api_send_text_message.assert_not_awaited()

    async def test_escalation_requires_confirmed_removals(self):
        self.g["membership"]["memberRole"]="admin"
        self.mod.rules.save(12,dict(words=["spam"],words_action="remove",escalate=True,kick=True),0)
        await self.feed(1)
        self.api.api_send_messages.assert_not_awaited()
        self.mod.live[12]=time.time()-1
        await self.feed(2)
        await self.feed(3)
        self.api.api_send_messages.assert_awaited_once()
        db=self.mod.inbox.db
        db.execute("UPDATE discipline SET stamp=stamp-31")
        await self.feed(4)
        self.assertTrue(self.m["blockedByAdmin"])
        db.execute("UPDATE moderation_members SET until=1")
        await self.rook.members.expire()
        self.assertFalse(self.m["blockedByAdmin"])
        db.execute("UPDATE discipline SET stamp=stamp-31")
        await self.feed(5)
        self.api.api_remove_members.assert_awaited_once_with(12,[31],False)
        self.assertEqual(self.rook.members.stats()[0]["steps"],3)

    async def test_moderator_cannot_enable_kick(self):
        self.mod.rules.save(12,dict(escalate=True,kick=True),0)
        with self.assertRaises(ReviewError):
            await self.action("enable",revision=1,confirm=True)
        self.assertNotIn(12,self.mod.live)

    async def test_forgive_and_expire(self):
        self.mod.arm(12)
        self.mod.rules.save(12,dict(expire_days=7),0)
        for rev,key in enumerate(["warn","strike","unwarn","warn"]):
            await self.action("member",mid=31,revision=rev,identity=identity(self.m),action=key,
                              reason="Rule 1",mention=mention(self.m),confirm=True)
        self.assertEqual(self.rook.members.stats()[0]["warnings"],1)
        self.mod.disarm(12)
        self.rook.members.age(time.time()+8*86400)
        row=self.rook.members.stats()[0]
        self.assertEqual((row["warnings"],row["strikes"]),(0,0))
        self.assertEqual(len(self.rook.members.history()),4)

    async def test_notes_and_scoped_exemptions(self):
        data=dict(mid=31,identity=identity(self.m))
        self.mod.rules.save(12,dict(words=["spam"],blocked=["bad.example"]),0)
        await self.action("memberSave",revision=0,note="Private note",skips=["words"],**data)
        self.assertNotIn("Private note",str(self.rook.state()))
        await self.feed(1)
        await self.feed(2,"spam https://bad.example")
        self.assertEqual([r["kind"] for r in self.mod.inbox.list()],["site"])
        self.assertEqual((await self.action("memberFile",**data))["note"],"Private note")
        self.m["memberId"]="new"
        await self.feed(3)
        self.assertEqual(len(self.mod.inbox.list()),2)
        with self.assertRaises(ReviewError):
            await self.action("memberFile",**data)

    async def test_joins_are_unique_and_time_limited(self):
        self.mod.rules.save(12,dict(raid=2),0)
        self.g["membership"]["memberId"]="self"
        self.mod.arm(12)
        now=time.time()
        for mid in [31,31]:
            await self.mod.joined(self.g,mid,now,now)
        self.assertIsNone(self.rook.raids.get(12))
        await self.mod.joined(self.g,42,now,now)
        await self.feed(1,"https://new.example")
        self.assertFalse(self.mod.inbox.list())
        row = self.rook.raids.get(12)
        self.assertEqual(row["until"]-row["started"],1800)
        self.assertEqual(len(self.rook.members.history()),1)
        self.rook.raids.db.execute("UPDATE raid_sessions SET until=0")
        await self.rook.raids.tick()
        self.assertIsNone(self.rook.raids.get(12))

    async def test_similar_is_review_only(self):
        self.mod.rules.save(12,dict(similar=True),0)
        self.mod.live[12]=time.time()-1
        for i,w in enumerate(["now","soon","today"],1):
            await self.feed(i,"Please buy my affordable green coffee beans "+w)
        case,=self.mod.inbox.list()
        self.assertEqual((case["kind"],case["status"]),("similar","pending"))
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_summary_private_opt_in(self):
        self.rook.contacts={7:"Test"}
        self.mod.recipient=7
        self.rook.members.log(12,31,"Member","Group","warn","Confidential")
        await self.rook.send_digest()
        self.api.api_send_text_message.assert_not_awaited()
        await self.rook.action(dict(op="daily",id=7,hour=10,confirm=True))
        self.rook.daily=(10,7,1)
        await self.rook.send_digest()
        await self.rook.send_digest()
        self.api.api_send_text_message.assert_awaited_once()
        dest,text=self.api.api_send_text_message.await_args.args
        self.assertEqual(dest,["direct",7])
        self.assertNotIn("Confidential",text)
        self.assertIn("Warnings: 1",text)
        await self.rook.action(dict(op="alerts",id=None))
        self.assertIsNone(self.rook.daily)
