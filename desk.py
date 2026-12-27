# SPDX-License-Identifier: AGPL-3.0-only
"""Interactive SimpleX reads and explicit, per-group moderation commands."""
from datetime import datetime, timezone
import json
import re
import time

from group_control import PENDING, digest, participant, text, valid
from members import identity
from name_protection import ProtectedNames, display
from moderation import ACTIVE, ORDINARY, ROLE_LEVEL, ReviewError, full_delete, group_name, label, timestamp

PAGE = 35
STALE = "This changed in SimpleX. Refresh and check it again."


def number(x):
    valid(type(x) is int and x > 0)
    return x


def ids(req):
    selected = req.get("selection")
    valid(isinstance(selected, list) and 1 <= len(selected) <= 50)
    keys = {number(x["id"]): x["key"] for x in selected}
    valid(len(keys) == len(selected))
    return keys


def connection_status(conn):
    status=(conn or {}).get("connStatus")
    return status.get("type") if isinstance(status,dict) else status


def check_group(data, gid, mid=None):
    group = data.get("groupInfo") or {}
    scope = data.get("groupChatScope")
    valid(data.get("type") == "group" and group.get("groupId") == gid
          and not group.get("useRelays") and not group.get("businessChat"), STALE)
    if mid is None:
        valid(not scope, STALE)
    else:
        valid(scope and scope.get("type") == "memberSupport"
              and (scope.get("groupMember_") or {}).get("groupMemberId") == mid, STALE)


def body(item):
    content = item.get("content", {}).get("msgContent") or {}
    filename = (item.get("file") or {}).get("fileName", "")
    return "\n".join(x for x in [content.get("text"), filename] if x) or content.get("type", "Message").capitalize()


def message(info, item, *, thread=False):
    meta, direction = item["meta"], item["chatDir"]
    member = direction.get("groupMember") or {}
    content = item.get("content", {}).get("msgContent") or {}
    reporter = content.get("type") == "report"
    quote = item.get("quotedItem") or {}
    author = label(member) if member else "Vena"
    own = info["membership"]
    rank = ROLE_LEVEL.get(own["memberRole"], 0)
    role = member.get("memberRole")
    removed = bool(meta.get("itemDeleted"))
    key = digest([info["groupId"], own["memberId"], own["memberRole"], full_delete(info),
                  meta["itemId"], meta.get("itemSharedMsgId"), meta.get("itemTs"),
                  meta.get("itemEdited"), removed, member.get("memberId"), role, content, body(item), quote.get("itemId")])
    allowed = (not thread and not removed and not meta.get("itemLive") and rank > 0
               and direction["type"] == "groupRcv" and member.get("groupId") == info["groupId"]
               and member.get("memberId") and member["memberId"] != own["memberId"]
               and role in (*ORDINARY, *ROLE_LEVEL) and rank >= ROLE_LEVEL.get(role, 0)
               and bool(meta.get("itemSharedMsgId")) and not reporter)
    return dict(id=meta["itemId"], key=key, author=author, role=role, mid=member.get("groupMemberId"),
                text="Marked deleted" if removed else body(item), stamp=timestamp(meta),
                kind=content.get("type"), edited=bool(meta.get("itemEdited")), removed=removed,
                quote="" if removed else (quote.get("content") or {}).get("text", "")[:3000],
                original=quote.get("itemId") if reporter else None, reason=content.get("reason") if reporter else None,
                allowed=bool(allowed), archive=bool(reporter and direction["type"]=="groupRcv" and rank and not removed))


class Desk:
    def __init__(self, rook):
        self.s = rook
        self.demo = rook.demo
        self.samples = {}

    @property
    def api(self):
        return self.s.mod.api

    def log(self, info, action):
        self.s.members.log(info["groupId"], 0, "Vena", group_name(info), "group", action)

    async def context(self, gid, feature=None, write=False):
        valid(gid in self.s.groups, "Group unavailable.")
        if write:
            valid(self.demo or (self.s.mode == "preview" and gid in self.s.mod.live and self.api),
                  "Preview only. Enable Live for this group first.")
        group = await self.s.control.info(gid, feature)
        valid(group["membership"]["memberStatus"] in ACTIVE, STALE)
        return group

    async def raw(self, cmd, *expected):
        result = await self.api.send_chat_cmd(cmd)
        valid(result.get("type") in expected and result.get("user",{}).get("userId",self.s.uid)==self.s.uid,
              "SimpleX did not confirm this action. Refresh before retrying.")
        return result

    def fake_item(self, info, member, iid, value, age=0, kind="text"):
        sent = member is None
        ts = datetime.fromtimestamp(time.time()-age, timezone.utc).isoformat()
        return {"meta": dict(itemId=iid, itemSharedMsgId=str(iid), itemTs=ts),
                "chatDir": dict(type="groupSnd" if sent else "groupRcv",groupMember=member),
                "content": dict(type="sndMsgContent" if sent else "rcvMsgContent",
                                msgContent=dict(type=kind,text=value))}

    async def demo_items(self, info, mid=None, direct=False):
        gid = info["groupId"]
        key = gid, mid, direct
        if key not in self.samples:
            members = await self.members(info)
            if mid:
                who = next(m for m in members if m["groupMemberId"]==mid)
                intro = "Hi, I’d like to join the group." if who["memberStatus"] in PENDING else "Could I ask about the rules?"
                items = [] if direct else [self.fake_item(info,who,5000,intro,240)]
            else:
                items = []
                for row in self.s.mod.inbox.db.execute("SELECT * FROM cases WHERE gid=?", (gid,)):
                    who = next((m for m in members if m["groupMemberId"]==row["mid"]), None)
                    for iid in json.loads(row["targets"]):
                        items.append(self.fake_item(info,who,iid,row["body"],iid))
                if items:
                    items.append(self.fake_item(info,members[-2],1001,"Thanks for sharing!",75))
                    items[-1]["meta"]["itemEdited"]=True
                    if gid==2:
                        report=self.fake_item(info,members[-2],1002,"Please check this comment.",50,"report")
                        report["content"]["msgContent"]["reason"]="community"
                        report["quotedItem"]={"itemId":items[0]["meta"]["itemId"],"content":items[0]["content"]["msgContent"]}
                        items.append(report)
            self.samples[key] = sorted(items,key=lambda i:i["meta"]["itemTs"])
        return self.samples[key]

    async def page(self, info, req, mid=None, contact=None):
        gid = info["groupId"]
        before = req.get("before")
        if before is not None:
            number(before)
        search = text(req.get("search",""),150)
        reports = req.get("view") == "reports"
        if self.demo:
            items = await self.demo_items(info,mid,contact is not None)
            items = [i for i in items if (before is None or i["meta"]["itemId"]<before)
                     and search.casefold() in body(i).casefold()
                     and (i["content"]["msgContent"]["type"]=="report")==reports][-PAGE:]
        else:
            ref = f"@{contact}" if contact else f"#{gid}" + (f"(_support:{mid})" if mid else "")
            flags = " content=report" if reports else ""
            if before:
                flags += f" before={before}"
            flags += f" count={PAGE}"
            if search:
                flags += " search="+search
            data = (await self.raw(f"/_get chat {ref}{flags}", "apiChat"))["chat"]
            ci = data["chatInfo"]
            if contact:
                valid(ci["type"]=="direct" and ci["contact"]["contactId"]==contact, STALE)
            else:
                check_group(ci, gid, mid)
            items = data["chatItems"]
        rows = []
        for i in reversed(items):
            content = i.get("content",{}).get("msgContent")
            if not content or (content["type"]=="report") != reports:
                continue
            m = message(info,i,thread=mid is not None)
            if reports and not m["archive"]:
                continue
            if contact and i["chatDir"]["type"]=="directRcv":
                m["author"]="Contact"
            rows.append(m)
        return dict(rows=rows, before=items[0]["meta"]["itemId"] if len(items)>=PAGE else None,
                    fullDelete=full_delete(info))

    async def item(self, info, iid):
        gid=info["groupId"]
        if self.demo:
            item=next((i for i in await self.demo_items(info) if i["meta"]["itemId"]==iid),None)
            valid(item, STALE)
            versions = [dict(text="Thanks!", stamp=timestamp(item["meta"])-20)] if item["meta"].get("itemEdited") else []
        else:
            r=await self.raw(f"/_get item info #{gid} {iid}", "chatItemInfo")
            check_group(r["chatItem"]["chatInfo"],gid)
            item=r["chatItem"]["chatItem"]
            valid(item["meta"]["itemId"]==iid, STALE)
            versions = [dict(text=v["msgContent"].get("text",""),stamp=timestamp({"itemTs":v["itemVersionTs"]}))
                        for v in r["chatItemInfo"]["itemVersions"]]
        valid(item.get("content",{}).get("msgContent"),"Original unavailable.")
        row=message(info,item)
        valid(row["kind"]!="report" or row["archive"], "Report unavailable.")
        row["versions"]=[] if row["removed"] else versions
        row["fullDelete"]=full_delete(info)
        return row

    async def moderate(self, info, req):
        gid=info["groupId"]
        keys=ids(req)
        archive=req["action"]=="archive"
        rows=[await self.item(info,iid) for iid in keys]
        valid(all(r["key"]==keys[r["id"]] and r["archive" if archive else "allowed"] for r in rows), STALE)
        mode=req.get("scope")
        if archive:
            valid(mode in ("me","staff"))
        elif any(r["role"] in ROLE_LEVEL for r in rows):
            valid(req.get("typed")=="REMOVE", "Type REMOVE to moderate staff posts.")
        if self.demo:
            for i in await self.demo_items(info):
                if i["meta"]["itemId"] in keys or (not archive and i.get("quotedItem",{}).get("itemId") in keys):
                    i["meta"]["itemDeleted"]={"type":"deleted"}
        else:
            # A second group read catches a role or deletion preference change during a long selection.
            latest=await self.context(gid,"remove",True)
            valid(full_delete(latest)==full_delete(info) and latest["membership"]["memberRole"]==info["membership"]["memberRole"]
                  and latest["membership"]["memberId"]==info["membership"]["memberId"], STALE)
            if archive:
                delete_mode="broadcast" if mode=="staff" else "internalMark"
                r=await self.raw(f"/_delete reports #{gid} "+",".join(map(str,keys))+" "+delete_mode,"chatItemsDeleted")
                results=r["chatItemDeletions"]
            else:
                results=await self.api.api_delete_member_chat_item(gid,list(keys))
            seen=set()
            for result in results:
                deleted=result["deletedChatItem"]
                check_group(deleted["chatInfo"],gid)
                seen.add(deleted["chatItem"]["meta"]["itemId"])
            valid(seen==set(keys),"Only some items were confirmed. Refresh before retrying.")
        self.s.mod.inbox.reconcile(gid, [] if archive else keys, keys if archive else [])
        self.log(info, ("Reports archived for staff" if mode=="staff" else "Reports archived for Vena")
                 if archive else f"Moderated {len(keys)} post(s)")

    async def members(self,info):
        gid=info["groupId"]
        if self.demo:
            await self.s.members.roster(gid)
            return [dict(groupId=gid,groupMemberId=m["id"],memberId=str(m["id"]),
                         localDisplayName=m["name"],memberRole=m["role"],memberStatus=m["status"],
                         memberProfile=dict(displayName=m["name"],fullName=m["name"],shortDescr=m.get("bio","")),
                         blockedByAdmin=m["blocked"],supportChat=m.get("support"))
                    for m in self.s.members.demo_rosters[gid]]
        raw = await self.api.api_list_members(gid)
        own = info["membership"]
        return [m for m in raw if m.get("groupId")==gid and m.get("memberId") and
                m.get("memberCategory")!="user" and m["memberId"]!=own["memberId"]
                and m["groupMemberId"]!=own["groupMemberId"] and m["memberRole"] in (*ORDINARY,*ROLE_LEVEL)]

    async def person(self,info,req):
        mid=number(req.get("mid"))
        member=next((m for m in await self.members(info) if m["groupMemberId"]==mid),None)
        valid(member and identity(member)==req.get("identity"), STALE)
        return member

    async def queue(self,info,view):
        rows=[]
        members = await self.members(info)
        if view == "requests":
            names = ProtectedNames(self.s.names.config(info["groupId"]), info, members)
        for member in members:
            status=member["memberStatus"]
            thread=member.get("supportChat")
            if view=="requests" and status not in PENDING:
                continue
            if view=="support" and (not thread or status not in ACTIVE):
                continue
            if view=="former" and (status not in ("left","removed") or
                                   ROLE_LEVEL.get(member["memberRole"],0)>ROLE_LEVEL[info["membership"]["memberRole"]]):
                continue
            rows.append(dict(**participant(member),unread=(thread or {}).get("unread",0),
                             note=member.get("memberProfile",{}).get("shortDescr","")))
            if view == "requests" and (warning := names.warning(display(member))):
                rows[-1]["nameWarning"] = warning
        return {"rows":sorted(rows,key=lambda r:(-r["unread"],r["name"].casefold()))}

    def check_thread(self,info,m,direct):
        active=m["memberStatus"] in ACTIVE
        if direct:
            pref=info["fullGroupPreferences"]["directMessages"]
            valid(active and (m.get("memberContactId") or
                  (pref["enable"]=="on" and ROLE_LEVEL.get(info["membership"]["memberRole"],0)>=ROLE_LEVEL.get(pref.get("role"),0))),
                  "Direct messages are disabled for this member.")
        else:
            valid(m["memberStatus"] in PENDING or (active and (m.get("supportChat") is not None or
                  (m["memberRole"] in ORDINARY and info["fullGroupPreferences"]["support"]["enable"]=="on"))),
                  "Member support is unavailable.")

    async def direct_contact(self,m):
        cid=m.get("memberContactId")
        if not cid or self.demo:
            return None,False
        contacts=await self.api.api_list_contacts(self.s.uid)
        contact=next((c for c in contacts if c["contactId"]==cid and c.get("contactStatus","active")=="active" and not c.get("isUser")),None)
        if not contact:
            return None,False
        ready=connection_status(contact.get("activeConn")) in ("ready","snd-ready","sndReady")
        return cid,not ready

    async def thread(self,info,req,m):
        direct=req.get("direct") is True
        self.check_thread(info,m,direct)
        contact,pending=await self.direct_contact(m) if direct else (None,False)
        if direct and not contact and not self.demo:
            return dict(rows=[],before=None,invite=True)
        page=await self.page(info,req,m["groupMemberId"],contact or (1 if direct else None))
        page["invite"]=False
        page["waiting"]=pending
        return page

    async def send(self,info,req,m):
        direct=req.get("direct") is True
        self.check_thread(info,m,direct)
        valid(m["memberStatus"]==req.get("status"), STALE)
        value=text(req.get("text"),4000,multiline=True)
        valid(value,"Enter a message.")
        gid,mid=info["groupId"],m["groupMemberId"]
        if self.demo:
            items=await self.demo_items(info,mid,direct)
            items.append(self.fake_item(info,None,5001+len(items),value))
        elif direct:
            contact,waiting=await self.direct_contact(m)
            valid(not waiting,"Wait for the contact to connect.")
            if contact:
                valid(not req.get("invite"), STALE)
                await self.api.api_send_text_message(["direct",contact],value)
            else:
                valid(req.get("invite") is True,"Confirm the contact invitation.")
                contact=m.get("memberContactId")
                if not contact:
                    c=await self.api.api_create_member_contact(gid,mid)
                    contact=number(c["contactId"])
                await self.api.api_send_member_contact_invitation(contact,{"type":"text","text":value})
                await self.s.refresh()
        else:
            ref=dict(chatType="group",chatId=gid,chatScope=dict(type="memberSupport",groupMemberId_=mid))
            sent=await self.api.api_send_text_message(ref,value)
            valid(len(sent)==1,"Reply unconfirmed. Check the conversation.")
            check_group(sent[0]["chatInfo"],gid,mid)
        self.log(info,"Direct message" if direct else "Support reply")

    async def decide(self,info,req,m):
        gid=info["groupId"]
        former=req["action"]=="cleanup"
        valid(m["memberStatus"]==req.get("status") and
              m["memberStatus"] in (("left","removed") if former else PENDING), STALE)
        if former:
            valid(req.get("typed")=="REMOVE" and req.get("fullDelete")==full_delete(info)
                  and ROLE_LEVEL.get(m["memberRole"],0)<=ROLE_LEVEL[info["membership"]["memberRole"]], STALE)
            mid=m["groupMemberId"]
            if self.demo:
                self.s.members.demo_rosters[gid]=[r for r in self.s.members.demo_rosters[gid] if r["id"]!=mid]
            else:
                removed=await self.api.api_remove_members(gid,[mid],True)
                valid(any(r["groupId"]==gid and r["groupMemberId"]==mid for r in removed),STALE)
            self.log(info,"Former member’s messages removed")
        else:
            action=req["action"]
            role=req.get("role","member")
            valid(role in ("member","observer"))
            await self.s.control.manage_member(info,action,dict(id=m["groupMemberId"],key=identity(m),role=role),
                                               await self.s.control.people(info) if self.demo else [participant(m)],None)
            self.log(info,"Request approved" if action=="approve" else "Request declined")

    async def bulk(self,info,req):
        gid=info["groupId"]
        keys=ids(req)
        current=[m for m in await self.members(info) if m["groupMemberId"] in keys]
        valid(len(current)==len(keys) and all(m["memberStatus"] in ACTIVE and m["memberRole"] in ORDINARY
              and keys[m["groupMemberId"]]==digest(participant(m)) for m in current), STALE)
        action=req["action"]
        role=req.get("role")
        block=action=="batchBlock"
        with_posts=req.get("withPosts") is True
        if action=="batchRole":
            valid(role in ("member","moderator","observer") and all(not m.get("blockedByAdmin") and
                  m["memberRole"]!=role for m in current),"Select unblocked members with a different role.")
        elif action=="batchKick":
            valid(req.get("typed")=="REMOVE" and req.get("fullDelete")==full_delete(info), STALE)
        else:
            valid(all(bool(m.get("blockedByAdmin"))!=block for m in current),STALE)
        if self.demo:
            for row in self.s.members.demo_rosters[gid]:
                if row["id"] not in keys:
                    continue
                if action=="batchKick":
                    row["status"]="removed"
                elif action=="batchRole":
                    row["role"]=role
                else:
                    row["blocked"]=block
        elif action=="batchKick":
            result=await self.api.api_remove_members(gid,list(keys),with_posts)
            valid({m["groupMemberId"] for m in result if m["groupId"]==gid}==keys.keys(),
                  "Some removals were not confirmed. Refresh the group.")
        else:
            if action=="batchRole":
                await self.api.api_set_members_role(gid,list(keys),role)
            else:
                await self.api.api_block_members_for_all(gid,list(keys),block)
            checked=await self.members(info)
            done={m["groupMemberId"] for m in checked if (m["memberRole"]==role if action=="batchRole"
                  else bool(m.get("blockedByAdmin"))==block)}
            valid(set(keys)<=done,"Only some changes were confirmed. Refresh the group.")
        if action in ("batchRole", "batchKick"):
            for mid in keys:
                self.s.waits.finish(gid, mid)
        if action!="batchRole":
            for m in current:
                self.s.members.clear_block(gid,m["groupMemberId"],identity(m))
        self.log(info,{"batchKick":"Removed","batchBlock":"Blocked","batchUnblock":"Unblocked",
                 "batchRole":"Changed roles for"}[action]+f" {len(keys)} members")

    async def profile(self,info,m,diagnose=False):
        data=participant(m)
        p=m.get("memberProfile",{})
        conn=m.get("activeConn") or {}
        data.update(full=p.get("fullName",""),bio=p.get("shortDescr",""),status=m["memberStatus"],
                    connection=connection_status(conn),verified=bool(conn.get("connectionCode")))
        pic=p.get("image","")
        if pic and len(pic)<25000 and re.fullmatch(r"data:image/(?:jpe?g|png);base64,[a-zA-Z0-9+/=]+",pic):
            data["image"]=pic.replace("data:image/jpg;", "data:image/jpeg;", 1)
        if info["membership"]["memberRole"] not in ROLE_LEVEL:
            return data
        for direct in (False,True):
            try:
                self.check_thread(info,m,direct)
                data["direct" if direct else "support"]=True
            except ReviewError:
                pass
        if diagnose and not self.demo:
            ref=f'#{info["groupId"]} {m["groupMemberId"]}'
            r=await self.raw("/_info "+ref,"groupMemberInfo")
            valid(identity(r["member"])==identity(m),STALE)
            stats=r.get("connectionStats_") or r.get("connectionStats") or {}
            queues=stats.get("rcvQueuesInfo",[])
            data.update(sync=stats.get("ratchetSyncState"),syncable=stats.get("ratchetSyncSupported",False),
                        receiving=[q["rcvServer"] for q in queues],sending=[q["sndServer"] for q in stats.get("sndQueuesInfo",[])],
                        switching=any(q.get("rcvSwitchStatus") for q in queues),
                        abortable=any(q.get("canAbortSwitch") for q in queues))
            if conn:
                result=await self.raw("/_get code "+ref,"groupMemberCode")
                valid(identity(result["member"])==identity(m),STALE)
                data["code"]=result["connectionCode"]
        elif diagnose:
            data.update(code="1234 5678 9012",connection="ready",sync="allowed",syncable=True,
                        sending=["demo.example"],receiving=["demo.example"])
        return data

    async def connection(self,info,m,req):
        valid(m["memberStatus"] in ACTIVE,STALE)
        action=req["action"]
        ref=f'#{info["groupId"]} {m["groupMemberId"]}'
        if action=="verify":
            code=text(req.get("code"),200)
            valid(re.fullmatch(r"[0-9 ]+",code),"Enter the numeric code from the other device.")
            if self.demo:
                ok=code.replace(" ","")=="123456789012"
            else:
                ok=(await self.raw(f"/_verify code {ref} {code}","connectionVerified"))["verified"]
            valid(ok,"Codes do not match. Check with this person.")
        elif not self.demo:
            cmd,expected={"sync":("sync","groupMemberRatchetSyncStarted"),
                          "switch":("switch","groupMemberSwitchStarted"),
                          "abort":("abort switch","groupMemberSwitchAborted")}[action]
            r=await self.raw(f"/_{cmd} {ref}",expected)
            valid(identity(r["member"])==identity(m),STALE)
        self.log(info,"Connection "+action)

    async def read(self,gid,req):
        view=req.get("view")
        feature={"former":"kick","reports":"reports","requests":"approve","support":"reports",
                 "thread":"reports","connection":"reports","batch":"block"}.get(view)
        info=await self.context(gid,feature)
        if view in ("messages","reports"):
            data = await self.page(info,req)
            if view=="messages" and not req.get("before") and not req.get("transcript"):
                ui=info.get("uiThemes") or {}
                data.update(wallpaper=self.s.control.wallpaper(info),colors={k:v.get("colors",{}) for k,v in ui.items() if k in ("light","dark")})
            return data
        if view=="item":
            result=await self.item(info,number(req.get("item")))
            if result["kind"]=="report":
                valid(ROLE_LEVEL.get(info["membership"]["memberRole"],0)>0,STALE)
            return result
        if view in ("requests","support","former"):  # loaded only when opened
            data=await self.queue(info,view)
        elif view=="batch":
            data={"rows":[]}
            for m in await self.members(info):
                if m["memberStatus"] in ACTIVE and m["memberRole"] in ORDINARY:
                    row=participant(m)
                    data["rows"].append(dict(row,key=digest(row)))
        elif view in ("profile","connection","thread"):
            m=await self.person(info,req)
            valid(m["memberStatus"] in ACTIVE|PENDING,STALE)
            if view=="thread":
                data=await self.thread(info,req,m)
            else:
                data=await self.profile(info,m,view=="connection")
        elif view=="qr":
            import segno
            snap=await self.s.control.snapshot(info,"link")
            valid(req.get("revision")==snap["revision"],STALE)
            url=snap["values"]["full" if req.get("full") else "url"]
            return {"matrix":[list(line) for line in segno.make_qr(url,error="L").matrix]}
        else:
            raise ReviewError("Unknown view.")
        return dict(data,fullDelete=full_delete(info))

    async def apply(self,gid,req):
        action=req.get("action")
        role={"moderate":"remove","archive":"reports","approve":"approve","kick":"kick","cleanup":"kick",
              "reply":"reports","batchKick":"kick","batchBlock":"block","batchUnblock":"block","batchRole":"role",
              "sync":"live","switch":"live","abort":"live","verify":"live","list":"tags","read":"local","unread":"local"}
        valid(action in role and req.get("confirm") is True)
        info=await self.context(gid,role[action],True)
        if action in ("archive","moderate"):  # verify IDs against the selected group
            await self.moderate(info,req)
        elif action.startswith("batch"):
            await self.bulk(info,req)
        elif action=="list":
            await self.s.control.edit_list(info,req)
        elif action in ("read","unread"):
            if not self.demo:
                if action=="read":
                    await self.raw(f"/_read chat #{gid}","cmdOk")
                await self.raw(f"/_unread chat #{gid} "+("on" if action=="unread" else "off"),"cmdOk")
            self.log(info,"Marked "+action)
        else:
            m=await self.person(info,req)
            if action in ("approve","kick","cleanup"):
                await self.decide(info,req,m)
            elif action=="reply":
                await self.send(info,req,m)
            else:
                await self.connection(info,m,req)

    async def setup(self,req):
        valid(not self.demo and self.s.mode=="preview" and self.api and req.get("confirm") is True)
        action=req.get("action")
        if action in ("checkLink","joinLink"):
            url=text(req.get("url"),10000)
            valid(url.startswith(("https://","simplex:/")) and not re.search(r"\s",url),"Paste a SimpleX group link.")
            plan,prepared=await self.api.api_connect_plan(self.s.uid,url)
            link=plan.get("groupLinkPlan") or {}
            profile=(link.get("groupSLinkData_") or {}).get("groupProfile",{})
            short=link.get("groupSLinkInfo_") or {}
            valid(plan["type"]=="groupLink" and link.get("type")=="ok" and not
                  (profile.get("publicGroup") or short.get("groupRelays") or short.get("publicGroupId")),
                  "Use a new invitation link for a regular group.")
            name=profile.get("displayName","Group name unavailable")
            key=digest([url,prepared,name,self.s.uid])
            if action=="checkLink":
                return dict(name=name,key=key)
            valid(req.get("key")==key,STALE)
            await self.api.api_connect(self.s.uid,req.get("incognito") is True,prepared)
        else:
            gid=number(req.get("id"))
            valid(action in ("decline","forget") and req.get("typed")=="DELETE")
            groups=await self.api.api_list_groups(self.s.uid)
            info=next((g for g in groups if g["groupId"]==gid),None)
            valid(info and not info.get("businessChat") and not info.get("useRelays") and
                  info["membership"]["memberStatus"] in (("invited",) if action=="decline" else
                  ("removed","left","deleted","rejected")) and group_name(info)==req.get("name"),STALE)
            await self.api.api_delete_chat("group",gid)
            self.s.mod.disarm(gid)
        await self.s.refresh()
