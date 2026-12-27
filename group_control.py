# SPDX-License-Identifier: AGPL-3.0-only
"""Native SimpleX group controls. Read current values on open and again before writing."""
import base64
from copy import deepcopy
import json
import re
import time

from simplex_chat.core import ChatAPIError

from members import identity
from name_protection import ProtectedNames, display
from moderation import (ACTIVE, REQUIRED_ROLES, ROLE_LEVEL, ReviewError, fingerprint,
                        full_delete, group_name, label, role_issue)

ROLES = ("observer", "author", "member", "moderator", "admin", "owner")
PENDING = {"pending_review", "pending_approval"}
INACTIVE = {"left", "deleted", "removed", "rejected", "unknown"}
PEOPLE = {"approve", "kick", "role", "hide", "block"}
ROLE_FEATURES = {"directMessages", "voice", "files", "simplexLinks", "sessions"}
LIMITS = {"timedMessages": "ttl", "comments": "duration"}
SECTIONS = {
    "profile": {"displayName", "fullName", "shortDescr", "description", "image", "chatLayout"},
    "admission": {"review", "history"},
    "permissions": ROLE_FEATURES | set(LIMITS) | {"fullDelete", "reactions", "reports", "support", "signMessages"},
    "advanced": {"commands"},
}
LOCAL = {"alias", "local", "retention", "appearance", "tags"}
ACTIONS = set(SECTIONS) | LOCAL | PEOPLE | {"link", "shortLink", "revoke", "invite", "leave", "delete", "clear"}
DANGEROUS = {"delete": "DELETE", "leave": "LEAVE", "clear": "CLEAR", "revoke": "REVOKE"}


def valid(ok, message="Check the selected setting."):
    if not ok:
        raise ReviewError(message)


def digest(obj):
    return fingerprint(json.dumps(obj, sort_keys=True, separators=(",", ":")))


def text(value, size, *, multiline=False):
    valid(isinstance(value, str) and len(value) <= size and "\0" not in value
          and (multiline or not re.search(r"[\r\n]", value)), "Check the text length and line breaks.")
    return value.strip()


def seconds(value, minimum=1):
    valid(type(value) is int and minimum <= value <= 2147483647, "Enter a valid duration.")
    return value


def photo(value):
    valid(isinstance(value, str) and len(value) <= 12500, "Use a smaller group image.")
    prefix, _, encoded = value.partition(",")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ReviewError("Choose a JPEG or PNG image.") from None
    valid((prefix in {"data:image/jpeg;base64", "data:image/jpg;base64"} and raw.startswith(b"\xff\xd8\xff")) or
          (prefix == "data:image/png;base64" and raw.startswith(b"\x89PNG\r\n\x1a\n")),
          "Choose a JPEG or PNG image.")
    # A browser canvas emits jpeg. The SimpleX 7.1 cores accept that command
    # but persist an empty image unless the wire format uses jpg.
    return value.replace("data:image/jpeg;", "data:image/jpg;", 1)


def commands(values, depth=0):
    valid(isinstance(values, list) and len(values) <= 50 and depth <= 3, "Check the menu size.")
    out = []
    for entry in values:
        valid(isinstance(entry, dict))
        name = text(entry.get("label"), 100)
        valid(name, "Give each command a label.")
        if entry.get("type") == "menu":
            out.append(dict(type="menu", label=name, commands=commands(entry.get("commands"), depth+1)))
        else:
            valid(entry.get("type") == "command")
            word = text(entry.get("keyword"), 100)
            valid(word and " " not in word, "Enter one keyword per command.")
            item = dict(type="command", label=name, keyword=word)
            if entry.get("params"):
                item["params"] = text(entry["params"], 250)
            out.append(item)
    return out


def edit_profile(info, section, changes):
    # Write only the edited fields into a fresh copy, preserving omitted and future fields.
    p = deepcopy(info["groupProfile"])
    full = info["fullGroupPreferences"]
    valid(changes and changes.keys() <= SECTIONS[section])
    for key, value in changes.items():
        if section == "profile":
            if key == "image":
                value = photo(value) if value != "" else ""
            elif key == "chatLayout":
                valid(value in ("", "classic", "terminal"))
            else:
                value = text(value, 8000 if key == "description" else 160 if key=="shortDescr" else 256, multiline=key=="description")
                valid(key != "displayName" or value, "Enter a group name.")
            if value or key in ("displayName", "fullName"):
                p[key] = value
            else:
                p.pop(key, None)
        elif key == "review":
            valid(type(value) is bool)
            admission = p.setdefault("memberAdmission", {})
            if value:
                admission["review"] = "all"
            else:
                admission.pop("review", None)
                if not admission:
                    p.pop("memberAdmission")
        else:
            valid(key in full, "This feature is unavailable in your SimpleX version.")
            prefs = p.setdefault("groupPreferences", {})
            if key == "commands":
                prefs[key] = commands(value)
                continue
            pref = {**deepcopy(full[key]), **deepcopy(prefs.get(key, {}))}
            if key in ROLE_FEATURES:
                valid(value in ("on", "off", *ROLES))
                pref["enable"] = "off" if value == "off" else "on"
                if value in ROLES:
                    pref["role"] = value
                else:
                    pref.pop("role", None)
            elif key in LIMITS:
                # Zero disables the feature. "on" enables it with no default limit.
                valid(type(value) is int or value == "on")
                pref["enable"] = "off" if value == 0 else "on"
                if value == "on":
                    pref.pop(LIMITS[key], None)
                elif value:
                    pref[LIMITS[key]] = seconds(value)
            else:
                valid(type(value) is bool)
                pref["enable"] = "on" if value else "off"
            prefs[key] = pref
    valid(p != info["groupProfile"], "No changes to save.")
    return p


def profile_view(info, section):
    profile, full = info["groupProfile"], info["fullGroupPreferences"]
    if section == "profile":
        data = {k:profile.get(k, "") for k in SECTIONS[section]}
        if data["image"]:
            data["image"] = data["image"].replace("data:image/jpg;", "data:image/jpeg;", 1)
        return data
    data = {}
    for k in SECTIONS[section]:
        if k == "review":
            data[k] = (profile.get("memberAdmission") or {}).get("review") == "all"
        elif k in full:
            pref = full[k]
            if k == "commands":
                data[k] = pref
            elif k in ROLE_FEATURES:
                data[k] = (pref.get("role") or "on") if pref["enable"] == "on" else "off"
            elif k in LIMITS:
                data[k] = (pref.get(LIMITS[k]) or "on") if pref["enable"]=="on" else 0
            else:
                data[k] = pref["enable"] == "on"
    return data


def demo_group(gid, name):
    prefs = {k:{"enable":"on" if k in {"voice","files","reactions","reports","support","simplexLinks"} else "off"}
             for k in set.union(*[SECTIONS[k] for k in ("permissions","advanced","admission")]) - {"review","commands"}}
    prefs["commands"] = []
    return dict(groupId=gid, membership=dict(groupId=gid, memberRole="owner", memberStatus="connected",
                groupMemberId=-1, memberId="demo",memberProfile=dict(displayName="Vena Guard")), groupProfile=dict(displayName=name, fullName=""),
                localDisplayName=name, fullGroupPreferences=prefs, chatSettings=dict(enableNtfs="all",favorite=False))


def local_view(info):
    settings = info["chatSettings"]
    receipt = settings.get("sendRcpts")
    ui = info.get("uiThemes") or {}
    return dict(alias=info.get("localAlias",""), favorite=settings["favorite"], notifications=settings["enableNtfs"],
                receipts="default" if receipt is None else "on" if receipt else "off",
                retention=info.get("chatItemTTL",-1), layout=ui.get("chatLayout",""),
                customTheme=bool(ui.get("light") or ui.get("dark")), tags=info.get("chatTags",[]))


def participant(m):
    return dict(id=m["groupMemberId"], name=label(m), role=m["memberRole"], status=m["memberStatus"],
                hidden=not m.get("memberSettings",{}).get("showMessages",True),
                blocked=m.get("blockedByAdmin",False), key=identity(m))


class GroupControl:
    def __init__(self, rook):
        self.rook = rook
        self.demo = rook.demo
        self.sandbox = {gid:demo_group(gid,g["name"]) for gid,g in rook.groups.items()} if self.demo else {}
        self.links = {}
        self.demo_tags = [{"id":1,"name":"Community"}]
        self.wallpapers = {}

    async def create(self, req):
        valid(req.get("confirm") is True and not self.demo and self.api and self.rook.mode=="preview",
              "Connect to SimpleX before creating a group.")
        name=text(req.get("name"),128)
        valid(name, "Enter a group name.")
        profile = dict(displayName=name,fullName="")
        if req.get("incognito") is True:
            r = await self.api.send_chat_cmd(f"/_group {self.rook.uid} incognito=on "+json.dumps(profile))
            valid(r["type"]=="groupCreated","Could not create this group.")
            group = r["groupInfo"]
        else:
            group = await self.api.api_new_group(self.rook.uid,profile)
        self.rook.mod.disarm(group["groupId"])
        await self.rook.refresh()

    @property
    def api(self):
        return self.rook.mod.api

    async def info(self, gid, feature=None):
        if self.demo:
            return self.sandbox[gid]
        chat = await self.rook.mod.checked_group(gid, feature)
        return chat["chatInfo"]["groupInfo"]

    async def people(self, info):
        gid = info["groupId"]
        members = await self.rook.desk.members(info)
        if self.demo:
            people = [m for m in self.rook.members.demo_rosters[gid] if m["status"] not in INACTIVE]
        else:
            people = [participant(m) for m in members if m["memberStatus"] not in INACTIVE]
        pending = {m["groupMemberId"]: display(m) for m in members if m["memberStatus"] in PENDING}
        if pending:
            names = ProtectedNames(self.rook.names.config(gid), info, members)
            for row in people:
                if row["id"] in pending:
                    row["nameWarning"] = names.warning(pending[row["id"]])
        return people

    async def link(self, gid):
        if self.demo:
            return self.links.get(gid)
        try:
            return await self.api.api_get_group_link(gid)
        except ChatAPIError as exc:
            if (exc.chat_error or {}).get("storeError",{}).get("type") == "groupLinkNotFound":
                return None
            raise

    async def tag_list(self):
        if self.demo:
            return deepcopy(self.demo_tags)
        r = await self.api.send_chat_cmd(f"/_get tags {self.rook.uid}")
        valid(r["type"]=="chatTags")
        return [{"id":t["chatTagId"], "name":t["chatTagText"]} for t in r["userTags"]]

    async def snapshot(self, info, section, source=None):
        gid, own = info["groupId"], info["membership"]
        role = own["memberRole"]
        data, extra = {}, None
        if section in SECTIONS:
            data = profile_view(info, section)
            extra = (info["groupProfile"], info["fullGroupPreferences"])
        elif section in LOCAL:
            data = local_view(info)
            if section=="local":
                data["large"] = sum(m["status"] in ACTIVE for m in await self.people(info)) > 20
            if section=="appearance":
                extra = info.get("uiThemes")
                data["colors"] = {k:v.get("colors",{}) for k,v in (extra or {}).items() if k in ("light","dark")}
                data["wallpaper"] = bool(self.wallpaper(info))
            if section=="tags":
                data["available"] = await self.tag_list()
        elif section == "people":
            data["members"] = await self.people(info)
        elif section == "invite":
            valid(not role_issue(role,"invite"),"Admin access is required for invitations.")
            if source is not None:
                valid(type(source) is int and source!=gid and source in self.rook.groups,"Select another group.")
                via=await self.info(source)
                dm=via["fullGroupPreferences"]["directMessages"]
                mine=via["membership"]["memberRole"]
                valid(self.demo or (dm["enable"]=="on" and mine!="observer" and
                      ROLE_LEVEL.get(mine,0)>=ROLE_LEVEL.get(dm.get("role"),0)),
                      "Vena needs direct message permission in the source group.")
                data["via"]=source
                data["contacts"]=[dict(id=m["id"],key=m["key"],name=m["name"])
                                  for m in await self.people(via) if m["status"] in ACTIVE]
                extra=(via["membership"]["memberId"],group_name(via))
            elif self.demo:
                data["contacts"] = [{"id":7,"name":"Bailey"},{"id":8,"name":"Robin"}]
            else:
                contacts = await self.api.api_list_contacts(self.rook.uid)
                data["contacts"] = [{"id":c["contactId"], "name":c["localDisplayName"]} for c in contacts
                    if c.get("contactStatus","active")=="active" and not c.get("isUser")]
        elif section == "link":
            valid(not role_issue(role,"link"),"Admin access is required for group links.")
            link = await self.link(gid)
            if link:
                extra = link["groupLinkId"]
                contact = link["connLinkContact"]
                data = dict(role=link["acceptMemberRole"],url=contact.get("connShortLink") or contact["connFullLink"],
                            full=contact["connFullLink"])
        else:
            valid(section in {"leave","clear","delete"})
        version = digest([gid, own["memberId"], role, full_delete(info), group_name(info), section, data, extra])
        return dict(values=data,revision=version,fullDelete=full_delete(info),role=role,name=group_name(info),live=gid in self.rook.mod.live)

    async def handle(self, gid, req):
        section = req.get("section")
        valid(isinstance(section,str) and section in (ACTIONS - PEOPLE - {"revoke","shortLink"}) | {"people"})
        if req["op"]=="groupRead":
            return await self.snapshot(await self.info(gid), section, req.get("source"))
        action = req.get("action")
        valid(isinstance(action,str) and action in ACTIONS and
              section == ("people" if action in PEOPLE else "link" if action in ("revoke","shortLink") else action))
        valid(req.get("confirm") is True, "Confirm this change.")
        valid(self.demo or gid in self.rook.mod.live, "Preview only. Enable Live for this group first.")
        info = await self.info(gid, action)
        snap = await self.snapshot(info,section,req.get("source"))
        valid(req.get("revision")==snap["revision"], "Group changed. Reopen this section and check the latest settings.")
        changes = req.get("changes")
        valid(isinstance(changes,dict))
        if action in DANGEROUS:
            valid(req.get("typed")==DANGEROUS[action], "Type the confirmation word.")
        if action in SECTIONS:
            p = edit_profile(info,action,changes)
            if self.demo:
                info["groupProfile"] = p
                info["localDisplayName"] = p["displayName"]
                info["fullGroupPreferences"].update(p.get("groupPreferences",{}))
            else:
                updated = await self.api.api_update_group_profile(gid,p)
                valid(updated["groupId"]==gid and profile_view(updated,action)==profile_view(
                    dict(info,groupProfile=p,fullGroupPreferences={**info["fullGroupPreferences"],**p.get("groupPreferences",{})}),action),
                    "SimpleX returned different settings. Reopen the group to check.")
                info = updated
            if action == "admission" and "review" in changes:
                self.rook.raids.override(gid)
            self.rook.groups[gid]["name"] = group_name(info)
            self.rook.groups[gid]["fullDelete"] = full_delete(info)
        elif action in LOCAL:
            await self.local(info,action,changes,snap["values"])
        elif action in PEOPLE:
            await self.manage_member(info,action,changes,snap["values"]["members"],req.get("typed"))
        elif action in ("link","revoke","shortLink"):
            await self.change_link(gid,action,changes,snap["values"])
        elif action == "invite":
            contacts={c["id"]:c for c in snap["values"]["contacts"]}
            selected=changes.get("ids",[changes.get("id")])
            valid(isinstance(selected,list) and 1<=len(selected)<=50 and all(type(i) is int and i in contacts for i in selected)
                  and len(set(selected))==len(selected),"Select up to 50 different people.")
            role=changes.get("role")
            self.check_role(snap["role"],role,req.get("typed"))
            via=snap["values"].get("via")
            for index,cid in enumerate(selected):
                if self.demo:
                    roster=self.rook.members.demo_rosters.setdefault(gid,[])
                    mid=max([r["id"] for r in roster]+[1000])+1
                    roster.append(dict(id=mid,name=contacts[cid]["name"],role=role,status="invited",
                                       key=fingerprint(str(mid)),hidden=False,blocked=False))
                else:
                    try:
                        if index:
                            latest=await self.info(gid,"invite")
                            valid(latest["membership"]["memberRole"]==snap["role"])
                        m=(await self.api.api_add_member_via_group(gid,via,cid,role) if via is not None
                           else await self.api.api_add_member(gid,cid,role))
                        valid(m.get("groupId")==gid)
                    except Exception:
                        raise ReviewError(f"{index} of {len(selected)} invitations confirmed. Check the group before retrying.") from None
        elif action=="clear":
            if not self.demo:
                await self.command(f"/_clear chat #{gid}", "chatCleared")
        elif action in ("leave","delete"):
            valid(not changes)
            if not self.demo:
                if action=="delete":
                    await self.api.api_delete_chat("group",gid)
                else:
                    await self.api.api_leave_group(gid)
            self.rook.mod.disarm(gid)
            self.rook.groups.pop(gid,None)
            if not self.demo and action=="leave":
                await self.rook.refresh()
        self.rook.members.log(gid,0,"Vena",group_name(info),"group",action)

    @staticmethod
    def check_role(mine, new, typed, *, approval=False):
        valid(new in ROLES)
        if approval and mine=="moderator":
            valid(new in ("observer","member"), "A moderator can approve up to Member.")
        else:
            valid(ROLE_LEVEL.get(new,0)<=ROLE_LEVEL[mine],"You can’t grant a higher role than Vena’s.")
        if new=="owner":
            valid(typed=="OWNER","Type OWNER to grant full control.")

    async def command(self, string, expected="cmdOk"):
        result = await self.api.send_chat_cmd(string)
        valid(result["type"] == expected,"Action unconfirmed. Check SimpleX before trying again.")

    async def change_link(self,gid,action,changes,old):
        if action=="shortLink":
            valid(old and old["url"]==old["full"] and not changes)
            if self.demo:
                self.links[gid]["connLinkContact"]["connShortLink"]="Demo short link"
            else:
                await self.command(f"/_short link #{gid}", "groupLink")
        elif action=="revoke":
            valid(old and not changes)
            if self.demo:
                self.links.pop(gid)
            else:
                await self.api.api_delete_group_link(gid)
        else:
            role = changes.get("role")
            valid(role in ("observer","member") and role!=old.get("role"))
            if self.demo:
                self.links[gid] = {"groupLinkId":"demo","acceptMemberRole":role,
                                   "connLinkContact":{"connFullLink":f"Demo invitation for group {gid}"}}
            elif old:
                await self.api.api_set_group_link_member_role(gid,role)
            else:
                await self.api.api_create_group_link(gid,role)

    async def manage_member(self,info,action,changes,people,typed):
        gid, mine = info["groupId"],info["membership"]["memberRole"]
        mid = changes.get("id")
        valid(type(mid) is int)
        m = next((row for row in people if row["id"]==mid),None)
        valid(m and m["key"]==changes.get("key"),"Membership changed. Refresh the list.")
        valid(m["status"] in PENDING or m["status"]=="invited" or m["status"] in ACTIVE,
              "Member is still connecting.")
        if action!="hide":
            valid(ROLE_LEVEL.get(m["role"],0)<=ROLE_LEVEL[mine],"Vena can’t act on a higher role.")
            if m["role"]=="owner":
                valid(typed=="OWNER","Type OWNER to change this owner’s access.")
        if action=="kick":
            with_posts=changes.get("withPosts",False)
            valid(type(with_posts) is bool)
            if with_posts:
                valid(typed=="REMOVE" and m["role"]!="owner","Type REMOVE to remove a member and their posts.")
            if self.demo:
                m["status"]="removed"
            else:
                removed=await self.api.api_remove_members(gid,[mid],with_posts)
                valid(any(i["groupId"]==gid and i["groupMemberId"]==mid for i in removed),
                      "Removal unconfirmed. Check the group before trying again.")
            self.rook.members.clear_block(gid,mid,m["key"])
            self.rook.waits.finish(gid, mid)
        elif action in ("approve","role"):
            role=changes.get("role")
            self.check_role(mine,role,typed,approval=action=="approve")
            valid((m["status"] in PENDING)==(action=="approve"))
            if action=="approve":
                if self.demo:
                    m.update(role=role,status="connected")
                    m.pop("nameWarning", None)
                    await self.rook.names.scan(gid)
                else:
                    accepted=await self.api.api_accept_member(gid,mid,role)
                    valid(accepted["groupId"]==gid and accepted["groupMemberId"]==mid,
                          "Approval unconfirmed. Check the group.")
                    if role == "member":
                        await self.rook.mod.joined(info, mid, time.time(), member=accepted)
                    await self.rook.names.joined(gid, accepted)
            else:
                valid(role!=m["role"],"Choose a different role.")
                valid(not m["blocked"],"Lift the posting ban first.")
                if self.demo:
                    m["role"]=role
                else:
                    await self.api.api_set_members_role(gid,[mid],role)
                    after=await self.people(info)
                    valid(any(r["key"]==m["key"] and r["role"]==role for r in after),
                          "Role unconfirmed. Refresh the group before trying again.")
                self.rook.waits.finish(gid, mid)
        else:
            valid(m["status"] in ACTIVE)
            key = "hidden" if action=="hide" else "blocked"
            value = changes.get("value")
            valid(type(value) is bool and value!=m[key])
            if action=="hide":
                if not self.demo:
                    await self.command(f"/_member settings #{gid} {mid} "+json.dumps({"showMessages":not value}))
            else:
                # Separate, explicit SimpleX operation. Never reset another user's block with a timer.
                valid(m["role"] in ("member","author","observer"),"Staff are protected from posting bans.")
                if not self.demo:
                    await self.api.api_block_members_for_all(gid,[mid],value)
                    after=await self.people(info)
                    valid(any(r["key"]==m["key"] and r[key] is value for r in after),
                          "Posting status unconfirmed. Check SimpleX.")
                self.rook.members.clear_block(gid,mid,m["key"])
            if self.demo:
                m[key]=value

    async def edit_list(self,info,req):
        snap=await self.snapshot(info,"tags")
        valid(req.get("revision")==snap["revision"],"Lists changed. Reopen Chat lists.")
        op,tid=req.get("mode"),req.get("tag")
        current=snap["values"]["available"]
        valid(op in ("create","rename","delete","up","down"))
        if op!="create":
            valid(type(tid) is int and any(t["id"]==tid for t in current))
            idx=next(i for i,t in enumerate(current) if t["id"]==tid)
        expected="cmdOk"
        if op in ("create","rename"):
            name=text(req.get("name"),64)
            valid(name and not any(t["name"].casefold()==name.casefold() for t in current),"Choose a new list name.")
            if op=="create":
                cmd="/_create tag "
                expected="chatTags"
                current.append(dict(id=max([t["id"] for t in current]+[0])+1,name=name))
            else:
                cmd=f"/_update tag {tid} "
                current[idx]["name"]=name
            cmd+=json.dumps({"text":name})
        elif op=="delete":
            valid(req.get("typed")=="DELETE","Type DELETE to confirm.")
            cmd=f"/_delete tag {tid}"
            current.pop(idx)
            if self.demo:
                for group in self.sandbox.values():
                    group["chatTags"]=[n for n in group.get("chatTags",[]) if n!=tid]
        else:
            other=idx+(-1 if op=="up" else 1)
            valid(0<=other<len(current))
            current[other],current[idx]=current[idx],current[other]
            cmd="/_reorder tags "+",".join(str(t["id"]) for t in current)
        if self.demo:
            self.demo_tags=current
        else:
            await self.command(cmd,expected)
        self.rook.desk.log(info,"Chat lists updated")

    def wallpaper(self,info):
        ui=info.get("uiThemes") or {}
        name=ui.get("light",{}).get("wallpaper",{}).get("imageFile","")
        if not re.fullmatch(r"(?:rook|scout)-[a-f0-9]{64}\.jpg",name):
            return None
        if self.demo:
            return self.wallpapers.get(name)
        file=self.rook.folder/"wallpapers"/name
        if file.is_file() and file.stat().st_size<380000:
            return "data:image/jpeg;base64,"+base64.b64encode(file.read_bytes()).decode()

    def custom_theme(self,ui,changes):
        colors=changes.get("colors",{})
        valid(isinstance(colors,dict) and set(colors)<={"light","dark"})
        picture=changes.get("picture")
        if picture:
            valid(isinstance(picture,str) and picture.startswith("data:image/jpeg;base64,") and len(picture)<500000)
            raw=base64.b64decode(picture.split(",")[1],validate=True)
            valid(raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"))
            name="rook-"+fingerprint(picture)+".jpg"
            if self.demo:
                self.wallpapers[name]=picture
            else:
                folder=self.rook.folder/"wallpapers"
                folder.mkdir(exist_ok=True)
                (folder/name).write_bytes(raw)
        for mode in ("light","dark"):
            prefs=ui.setdefault(mode,dict(mode=mode,colors={}))
            if picture:
                prefs["wallpaper"]=dict(imageFile=name,scaleType="fill",scale=1)
            elif picture=="":
                prefs.pop("wallpaper",None)
            values=colors.get(mode,{})
            valid(isinstance(values,dict) and set(values)<={"accent","accentVariant","secondary","secondaryVariant",
                  "background","menus","title","accentVariant2","sentMessage","sentReply","receivedMessage","receivedReply"})
            for key,value in values.items():
                valid(isinstance(value,str) and re.fullmatch("#[a-fA-F0-9]{6}",value),"Use six-digit hex colors.")
                r,g,b=bytes.fromhex(value[1:])
                valid(b<=r or b<=g and g-b>=30,"Choose a warm or green color.")
                prefs["colors"][key]="#FF"+value[1:].upper()

    async def local(self,info,section,changes,old):
        gid=info["groupId"]
        expected="cmdOk"
        if section=="local":
            valid(changes.keys()<={"favorite","notifications","receipts"})
            valid(not old.get("large") or "receipts" not in changes, "Receipts are off for large groups.")
            opts={**old,**changes}
            valid(opts["notifications"] in ("all","none","mentions") and type(opts["favorite"]) is bool
                  and opts["receipts"] in ("default","on","off"))
            settings=dict(info["chatSettings"],enableNtfs=opts["notifications"], favorite=opts["favorite"])
            if opts["receipts"]=="default":
                settings.pop("sendRcpts",None)
            else:
                settings["sendRcpts"]=opts["receipts"]=="on"
            command=f"/_settings #{gid} "+json.dumps(settings)
            info["chatSettings"]=settings
        elif section=="alias":
            alias=text(changes.get("alias"),128)
            command=f"/_set alias #{gid}"+(" "+alias if alias else "")
            expected="groupAliasUpdated"
            info["localAlias"]=alias
        elif section=="retention":
            ttl=seconds(changes.get("retention"),-1)
            valid(ttl in (-1,0) or ttl>=60)
            command=f"/_ttl {self.rook.uid} #{gid} "+("default" if ttl==-1 else str(ttl))
            if ttl==-1:
                info.pop("chatItemTTL",None)
            else:
                info["chatItemTTL"]=ttl
        elif section=="tags":
            tags=changes.get("tags")
            valid(isinstance(tags,list) and all(type(i) is int for i in tags)
                  and set(tags)<={t["id"] for t in old["available"]})
            command=f"/_tags #{gid}"+(" "+",".join(map(str,tags)) if tags else "")
            info["chatTags"]=tags
            expected="tagsUpdated"
        else:
            ui=deepcopy(info.get("uiThemes") or {})
            layout=changes.get("layout",old["layout"])
            valid(layout in ("","classic","terminal"))
            if layout:
                ui["chatLayout"]=layout
            else:
                ui.pop("chatLayout",None)
            palette=changes.get("theme","keep")
            valid(palette in ("keep","default","leaf","amber","custom"))
            if palette=="custom":
                self.custom_theme(ui,changes)
            elif palette=="default":
                ui.pop("light",None)
                ui.pop("dark",None)
            elif palette!="keep":
                # The core expects eight hexadecimal digits per color (including alpha).
                for mode,leaf,amber,background in (("light","#FF41662D","#FF8B4B16","#FFF7F7F3"),
                                                   ("dark","#FFB6DC99","#FFF5BD77","#FF191A17")):
                    override=ui.setdefault(mode,dict(mode=mode,colors={}))
                    override["colors"].update(accent=leaf if palette=="leaf" else amber,background=background)
            info["uiThemes"]=ui
            info["uiThemes"]=ui
            command=f"/_set theme #{gid}"+(" "+json.dumps(ui) if ui else "")
        if not self.demo:
            await self.command(command,expected)
