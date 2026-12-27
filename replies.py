# SPDX-License-Identifier: AGPL-3.0-only
"""Local command catalog. Sending is a separate, session-only opt-in per group."""
import json
import re
import time

from moderation import ACTIVE, ReviewError, received, timestamp
from project import SOURCE_OFFER, SOURCE_URL

BUILTINS = {"rules":"Group rules", "help":"Help", "faq":"FAQ", "links":"Useful links", "admins":"Contact admins"}
KEY = re.compile(r"[a-z][a-z0-9_-]{0,31}")
SPEAKERS = {"member","author","moderator","admin","owner"}


def validate_commands(rows):
    if not isinstance(rows, list) or len(rows)>40:
        raise ReviewError("Use up to 40 commands.")
    result = {}
    for row in rows:
        if not isinstance(row,dict) or any(not isinstance(row.get(k),str) for k in ("key","label","reply")):
            raise ReviewError("Check the command details.")
        key = row["key"].strip().removeprefix("/").lower()
        if not KEY.fullmatch(key):
            raise ReviewError("Start with a letter. Use up to 32 letters, numbers, dashes or underscores.")
        if key in result:
            raise ReviewError("This command already exists.")
        label, reply, enabled = row["label"].strip(), row["reply"].strip(), row.get("enabled")
        if not 1 <= len(label) <= 60 or "\n" in label or type(enabled) is not bool:
            raise ReviewError("Give each button a name up to 60 characters.")
        if len(reply)>2000 or "\0" in reply+label or (enabled and not reply and key!="help"):
            raise ReviewError("Add a reply up to 2,000 characters.")
        result[key]=dict(key=key,label=label,reply=reply,enabled=enabled)
    if not BUILTINS.keys() <= result.keys():
        raise ReviewError("Turn off built-in commands instead of deleting them.")
    return list(result.values())


def answer(rows, text):
    if not isinstance(text,str):
        return ""
    cmd = text.strip().lower()
    for row in rows:
        if row["enabled"] and cmd == "/"+row["key"]:
            if row["key"] != "help":
                return row["reply"]
            help_text = row["reply"] or "\n".join(
                "/" + r["key"] + " — " + r["label"] for r in rows if r["enabled"]
            )
            if SOURCE_URL in help_text.split():
                return help_text
            return f"{help_text}\n\n{SOURCE_OFFER}"
    return ""


class Replies:
    def __init__(self, mod):
        self.mod = mod
        self.db = mod.inbox.db
        self.db.execute("CREATE TABLE IF NOT EXISTS commands (gid INTEGER PRIMARY KEY, entries TEXT, revision INTEGER)")
        self.on = {}
        self.cooldown = {}
        self.errors = {}

    def stop(self, gid):
        self.on.pop(gid,None)
        self.errors.pop(gid,None)

    def reset(self):
        self.on.clear()
        self.cooldown.clear()
        self.errors.clear()

    def config(self, gid):
        row = self.db.execute("SELECT entries,revision FROM commands WHERE gid=?", (gid,)).fetchone()
        if row:
            return json.loads(row[0]),row[1]
        return [dict(key=k,label=v,reply="",enabled=k=="help") for k,v in BUILTINS.items()],0

    def view(self, gid):
        rows,revision = self.config(gid)
        return dict(rows=rows,revision=revision,on=gid in self.on,error=self.errors.get(gid,""))

    async def action(self,gid,data,demo):
        op=data["op"]
        if op=="replies":
            return self.view(gid)
        if op=="replyTest":
            rows=validate_commands(data.get("rows"))
            return {"text":answer(rows,data.get("text"))}
        if op=="replyOff":
            self.stop(gid)
            return
        rows,rev=self.config(gid)
        if rev!=data.get("revision") or (gid in self.on) != data.get("active"):
            raise ReviewError("Replies changed. Reopen Automatic replies.")
        if op=="replySave":
            rows=validate_commands(data.get("rows"))
            if gid in self.on and data.get("confirm") is not True:
                raise ReviewError("Confirm the change to active replies.")
            self.db.execute("INSERT OR REPLACE INTO commands VALUES(?,?,?)",(gid,json.dumps(rows),rev+1))
            if not any(r["enabled"] for r in rows):
                self.stop(gid)
            return
        if op!="replyOn" or data.get("confirm") is not True or not any(r["enabled"] for r in rows):
            raise ReviewError("Choose a command and confirm automatic replies.")
        if not demo:
            chat=await self.mod.checked_group(gid,None)
            if chat["chatInfo"]["groupInfo"]["membership"]["memberRole"] not in SPEAKERS:
                raise ReviewError("Vena needs permission to post messages.")
        self.on[gid]=time.time()
        self.errors.pop(gid,None)

    async def handle(self,entry):
        if not self.on or not self.mod.api:
            return
        info,item=entry["chatInfo"],entry["chatItem"]
        group=info.get("groupInfo") or {}
        gid=group.get("groupId")
        if (gid not in self.on or info["type"]!="group" or info.get("groupChatScope")
                or group.get("businessChat") or group.get("useRelays")):
            return
        content,meta=received(item),item["meta"]
        if (not content or content["type"]!="text" or item.get("quotedItem") or item.get("file")
                or any(meta.get(k) for k in ("itemEdited","itemLive","forwardedByMember","itemForwarded"))):
            return
        member=item["chatDir"]["groupMember"]
        own=group.get("membership",{})
        mid=member.get("groupMemberId")
        now=time.time()
        if (not mid or mid==own.get("groupMemberId") or member.get("groupId")!=gid
                or member.get("memberRole") not in SPEAKERS or member.get("blockedByAdmin")
                or member.get("memberStatus","connected") not in ACTIVE or own.get("blockedByAdmin")
                or own.get("memberStatus") not in ACTIVE or own.get("memberRole") not in SPEAKERS
                or not max(now-30,self.on[gid])<=timestamp(meta)<=now+2):
            return
        text=content.get("text","").strip()
        if not text.startswith("/") or len(text)>33:
            return
        reply=answer(self.config(gid)[0],text)
        iid=meta["itemId"]
        keys=[((gid,"group"),2),((gid,"author",mid),10),((gid,"message",iid),60)]
        if (not reply or any(self.cooldown.get(k,0)>now for k,_ in keys)
                or self.mod.inbox.matching(gid,[iid])):
            return
        self.cooldown={k:v for k,v in self.cooldown.items() if v>now}
        self.cooldown.update({k:now+delay for k,delay in keys})
        try:
            sent=await self.mod.api.api_send_text_message(["group",gid],reply)
            if not sent or sent[0]["chatInfo"]["groupInfo"]["groupId"]!=gid:
                raise ReviewError("Unconfirmed reply.")
            self.errors.pop(gid,None)
        except Exception:
            self.errors[gid]="Reply unconfirmed. Check SimpleX."
