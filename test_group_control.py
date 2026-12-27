# SPDX-License-Identifier: AGPL-3.0-only
"""Group management against a fake transport, including concurrent edits and role changes."""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import AsyncMock

from app import Rook
from group_control import demo_group, profile_view
from moderation import ReviewError


class Controls(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s = Rook(Path(folder.name), demo=False)
        self.addAsyncCleanup(self.s.close)
        self.s.mode, self.s.uid = "preview", 1
        self.api = self.s.mod.api = AsyncMock()
        self.group = demo_group(9, "North")
        self.group["membership"]["groupMemberId"] = 8
        self.person = dict(groupId=9, groupMemberId=3, memberId="unique", memberRole="member",
                           memberStatus="connected",localDisplayName="Example",blockedByAdmin=False)
        self.api.api_list_members.return_value = [self.person, self.group["membership"]]
        self.api.api_list_groups.return_value = [self.group]
        self.api.api_list_contacts.return_value = [dict(contactId=12,localDisplayName="Contact")]
        async def chat(*_):
            return {"chatInfo":{"type":"group","groupInfo":deepcopy(self.group)}}
        async def profile(gid, data):
            self.assertEqual(gid,9)
            self.group["groupProfile"] = data
            self.group["fullGroupPreferences"].update(data.get("groupPreferences",{}))
            return self.group
        self.api.api_get_chat.side_effect = chat
        self.api.api_update_group_profile.side_effect = profile
        await self.s.refresh()

    async def arm(self,role="owner"):
        self.group["membership"]["memberRole"] = role
        await self.s.action(dict(op="enable",id=9,revision=0,confirm=True))

    async def read(self, section):
        return await self.s.action(dict(op="groupRead",id=9,section=section))

    async def change(self,section,values,action=None,snapshot=None,**kwargs):
        snap = snapshot or await self.read(section)
        req=dict(op="groupApply",id=9,section=section,action=action or section,
                 changes=values,confirm=True,revision=snap["revision"])
        await self.s.action({**req,**kwargs})

    async def test_picture_format_at_the_core_and_browser_boundaries(self):
        await self.arm()
        browser = "data:image/jpeg;base64,/9j/AA=="
        core = "data:image/jpg;base64,/9j/AA=="
        await self.change("profile", {"image": browser})
        self.assertEqual(self.group["groupProfile"]["image"], core)
        self.assertEqual((await self.read("profile"))["values"]["image"], browser)
        self.person["memberProfile"] = {"image": core}
        self.assertEqual((await self.s.desk.profile(self.group, self.person))["image"], browser)
        with self.assertRaises(ReviewError):
            await self.change("profile", {"image": "data:image/jpeg;base64,AAAA"})
        await self.change("profile", {"image": ""})
        self.assertNotIn("image", self.group["groupProfile"])

    async def test_read_without_writes_or_secret_in_poll(self):
        self.api.api_get_group_link.return_value={"groupLinkId":"123","acceptMemberRole":"member",
                                                 "connLinkContact":{"connFullLink":"private-invite"}}
        self.assertEqual((await self.read("link"))["values"]["url"],"private-invite")
        self.assertNotIn("private-invite", str(self.s.state()))
        with self.assertRaisesRegex(ReviewError,"Preview"):
            await self.change("profile",{"displayName":"New"})
        self.api.api_update_group_profile.assert_not_awaited()
        await self.arm("moderator")
        with self.assertRaisesRegex(ReviewError, "Admin"):
            await self.read("link")
        self.api.api_get_group_link.assert_awaited_once()
        self.assertIn("history",(await self.read("admission"))["values"])

    async def test_role_downgrade_paired_confirmation(self):
        await self.arm()
        before=await self.read("admission")
        self.group["membership"]["memberRole"]="admin"
        with self.assertRaisesRegex(ReviewError,"Owner"):
            await self.change("admission",{"history":True},snapshot=before)
        self.api.api_update_group_profile.assert_not_awaited()
        with self.assertRaisesRegex(ReviewError,"Owner"):
            await self.change("delete",{},typed="DELETE")
        self.api.api_delete_chat.assert_not_awaited()
        self.group["membership"]["memberRole"]="member"
        with self.assertRaises(ReviewError):
            await self.change("leave",{},typed="LEAVE")
        self.assertNotIn(9,self.s.mod.live)

    async def test_unrelated_fields_and_stale_edit(self):
        await self.arm()
        self.group["groupProfile"].update(description="Keep",unrecognized="untouched")
        initial=await self.read("permissions")
        await self.change("admission",dict(review=True,history=True))
        with self.assertRaisesRegex(ReviewError,"Group changed"):
            await self.change("permissions",dict(files="off"),snapshot=initial)
        await self.change("permissions",dict(files="admin",timedMessages=3600,reactions=False))
        p = self.group["groupProfile"]
        self.assertEqual((p["description"],p["unrecognized"]),("Keep","untouched"))
        self.assertEqual(p["memberAdmission"],{"review":"all"})
        self.assertEqual(p["groupPreferences"]["files"],{"enable":"on","role":"admin"})
        self.assertEqual(profile_view(self.group,"permissions")["timedMessages"],3600)
        await self.change("admission",{"review":False})
        self.assertNotIn("memberAdmission", self.group["groupProfile"])

    async def test_permission_roles_reports_and_optional_limits(self):
        await self.arm()
        changes = dict(reports=False, support=False, sessions="author", files="member",
                       signMessages=True, timedMessages="on", comments=600)
        self.group["groupProfile"]["groupPreferences"] = {
            "comments": {"enable":"off", "future":True}
        }
        await self.change("permissions", changes)
        prefs = self.group["groupProfile"]["groupPreferences"]
        self.assertEqual(prefs["comments"], {"enable":"on", "duration":600, "future":True})
        self.assertEqual(prefs["sessions"], {"enable":"on", "role":"author"})
        self.assertEqual(prefs["files"], {"enable":"on", "role":"member"})
        values = profile_view(self.group, "permissions")
        self.assertEqual({k:values[k] for k in changes}, changes)
        await self.change("permissions", dict(comments="on", timedMessages=120, sessions="on"))
        prefs = self.group["groupProfile"]["groupPreferences"]
        self.assertNotIn("duration", prefs["comments"])
        self.assertNotIn("role", prefs["sessions"])
        self.assertEqual(prefs["timedMessages"], {"enable":"on", "ttl":120})
        self.assertEqual(prefs["reports"]["enable"], "off")
        await self.change("permissions", dict(comments=0, timedMessages=0))
        values = profile_view(self.group, "permissions")
        self.assertEqual((values["comments"], values["timedMessages"]), (0, 0))

    async def test_missing_preferences_and_permission_gates(self):
        del self.group["fullGroupPreferences"]["sessions"]
        self.assertNotIn("sessions", (await self.read("permissions"))["values"])
        with self.assertRaisesRegex(ReviewError, "Live"):
            await self.change("permissions", dict(support=False))
        await self.arm()
        with self.assertRaisesRegex(ReviewError, "unavailable"):
            await self.change("permissions", dict(sessions="member"))
        self.group["membership"]["memberRole"] = "admin"
        with self.assertRaisesRegex(ReviewError, "Owner"):
            await self.change("permissions", dict(reports=False))
        self.api.api_update_group_profile.assert_not_awaited()

    async def test_bad_fields_and_missing_confirmation(self):
        await self.arm()
        for section,changes in [("profile",{"publicGroup":"X"}),("profile",{"image":"not an image"}),
                                ("permissions",{"files":"unknown"}),("permissions",{"timedMessages":-2}),
                                ("permissions",{"comments":True}),("permissions",{"comments":2147483648}),
                                ("permissions",{"sessions":"relay"}),("permissions",{"reports":"on"}),
                                ("advanced",{"commands":[{"type":"unknown","label":"a"}]}),
                                ("alias",{"alias":"line\n/_delete #9"}),("tags",{"tags":[-1]})]:
            self.api.send_chat_cmd.return_value={"type":"chatTags","userTags":[]}
            with self.assertRaises(ReviewError):
                await self.change(section,changes)
        with self.assertRaises(ReviewError):
            await self.change("profile",dict(displayName="X"),confirm=False)
        self.api.api_update_group_profile.assert_not_awaited()
        for key in ("clear","leave","delete"):
            with self.assertRaises(ReviewError):
                await self.change(key,{},typed="no")
        self.api.api_delete_chat.assert_not_awaited()
        self.api.api_leave_group.assert_not_awaited()

    async def test_owner_grants_and_stale_member(self):
        await self.arm()
        before=await self.read("people")
        member,=before["values"]["members"]
        self.assertEqual(member["id"],3)
        request=dict(id=3,key=member["key"],role="owner")
        with self.assertRaisesRegex(ReviewError,"OWNER"):
            await self.change("people",request,"role")
        self.person["memberId"]="other"
        with self.assertRaisesRegex(ReviewError,"Group changed"):
            await self.change("people",request,"role",before,typed="OWNER")
        self.api.api_set_members_role.assert_not_awaited()
        with self.assertRaises(ReviewError):
            await self.change("people",dict(id=8,key="demo"),"kick")

    async def test_admin_and_moderator(self):
        await self.arm("moderator")
        self.person["memberStatus"]="pending_review"
        member,=(await self.read("people"))["values"]["members"]
        req=dict(id=3,key=member["key"],role="member")
        self.api.api_accept_member.return_value=self.person
        await self.change("people",req,"approve")
        self.api.api_accept_member.assert_awaited_once_with(9,3,"member")
        with self.assertRaisesRegex(ReviewError,"Admin"):
            await self.change("people",req,"kick")
        await self.arm("admin")
        self.person["memberStatus"]="connected"
        with self.assertRaises(ReviewError):
            await self.change("people",dict(req,role="owner"),"role",typed="OWNER")
        async def change_role(gid,ids,role):
            self.person["memberRole"]=role
        self.api.api_set_members_role.side_effect=change_role
        await self.change("people",dict(req,role="moderator"),"role")
        self.api.api_set_members_role.assert_awaited_once_with(9,[3],"moderator")
        self.api.api_remove_members.return_value=[self.person]
        await self.change("people",req,"kick")
        self.api.api_remove_members.assert_awaited_once_with(9,[3],False)

    async def test_group_link_revision_and_permissions(self):
        await self.arm("admin")
        self.api.api_get_group_link.return_value=dict(groupLinkId="first",acceptMemberRole="member",
                                                     connLinkContact=dict(connFullLink="dummy"))
        before=await self.read("link")
        self.api.api_get_group_link.return_value["groupLinkId"]="new"
        with self.assertRaisesRegex(ReviewError,"Group changed"):
            await self.change("link",{},"revoke",before,typed="REVOKE")
        self.api.api_delete_group_link.assert_not_awaited()
        await self.change("link",{"role":"observer"})
        self.api.api_set_group_link_member_role.assert_awaited_once_with(9,"observer")
        self.api.api_add_member.return_value=self.person
        await self.change("invite",{"id":12,"role":"member"})
        self.api.api_add_member.assert_awaited_once_with(9,12,"member")

    async def test_owner_removal_guard(self):
        await self.arm()
        await self.change("delete",{},typed="DELETE")
        self.api.api_delete_chat.assert_awaited_once_with("group",9)
        self.assertNotIn(9,self.s.groups)
        self.assertNotIn(9,self.s.mod.live)

    async def test_isolated_demo_and_shared_roster(self):
        demo=Rook(self.s.folder, demo_only=True)
        self.addAsyncCleanup(demo.close)
        with self.assertRaisesRegex(ReviewError,"isolated"):
            await demo.action({"op":"connect"})
        self.assertIsNone(demo.mod.api)
        snap=await demo.action(dict(op="groupRead",id=1,section="people"))
        person=snap["values"]["members"][0]
        await demo.action(dict(op="groupApply",id=1,section="people",action="role",confirm=True,
                               changes=dict(id=person["id"],key=person["key"],role="admin"),revision=snap["revision"]))
        roster=await demo.action(dict(op="roster",id=1))
        self.assertNotIn(person["id"],[m["mid"] for m in roster])

    async def test_empty_group_created_in_preview(self):
        self.api.api_new_group.return_value=demo_group(21,"Second")
        self.api.api_list_groups.return_value=[self.group,self.api.api_new_group.return_value]
        with self.assertRaises(ReviewError):
            await self.s.action(dict(op="newGroup",name="Second"))
        await self.s.action(dict(op="newGroup",name="Second",confirm=True))
        self.api.api_new_group.assert_awaited_once_with(1,{"displayName":"Second","fullName":""})
        self.assertIn(21,self.s.groups)
        self.assertNotIn(21,self.s.mod.live)
