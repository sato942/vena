# SPDX-License-Identifier: AGPL-3.0-only
"""Vena Guard • local SimpleX group moderation. Run with python app.py."""
import argparse
import asyncio
import base64
from contextlib import suppress
from datetime import datetime, timezone, timedelta
import json
import logging
import os
from pathlib import Path
import re
import secrets
import signal
import time

from aiohttp import web
from simplex_chat import Bot, BotProfile, SqliteDb

from moderation import (ACTIVE, REQUIRED_ROLES, Inbox, Moderator, ReviewError, fingerprint,
                        group_details, received, role_issue, timestamp)
from members import Members
from name_protection import KINDS as NAME_CASES, NameProtection
from group_control import GroupControl
from desk import Desk
from rules import NAME_RULES, STEP_RULES, rule_role, signature, wait_duration, escalation_rules, simulate_escalation, validate
from posting_wait import PostingWait
from raid_protection import RaidProtection
from replies import Replies, SPEAKERS
from project import SOURCE_OFFER, SOURCE_URL, VERSION
from rook_runtime import ROOT, check_runtime, data_directory, native_setup
from rook_access import Access, issue_local_code
from room_access import RoomAccess
from yarl import URL

native_setup()
STATE = data_directory()
GUARD_IMAGE = "data:image/png;base64," + base64.b64encode((ROOT / "web" / "rook-profile.png").read_bytes()).decode("ascii")
LOG = logging.getLogger("rook")
GROUP_EVENTS = {"contactConnected", "contactDeletedByContact", "receivedGroupInvitation",
                "receivedGroupInvitationViaGroup", "userJoinedGroup", "memberRole",
                "groupUpdated", "deletedMemberUser", "deletedMember", "groupDeleted", "leftMember"}


async def simulate(config, data):
    """Exercise the same rules without touching the connected API, inbox or real rate windows."""
    kind, text = data.get("kind"), data.get("text")
    count, mb = data.get("count", 1), data.get("mb", 1)
    if (kind not in ("text", "file", "image") or not isinstance(text, str) or len(text) > 1000
            or type(count) is not int or not 1 <= count <= 201 or type(mb) is not int or not 0 <= mb <= 20000):
        raise ReviewError("Check your sample message and numbers.")
    mod = Moderator(Inbox())
    try:
        mod.rules.save(1, config, 0)
        if data.get("new") and config.get("wait_minutes"):
            return {"action": "Read-only", "reason": "New members can post after " +
                    wait_duration(config["wait_minutes"]) + ". No warnings or strikes."}
        now = time.time()
        if data.get("new"):
            mod.rules.joined(1, 2, now - 60)
        member = {"groupId": 1, "groupMemberId": 2, "memberRole": "member", "localDisplayName": "Sample"}
        entry = {"chatInfo": {"type": "group", "groupInfo": {"groupId": 1, "localDisplayName": "Test"}}}
        item = entry["chatItem"] = {
            "chatDir": {"type": "groupRcv", "groupMember": member},
            "content": {"type": "rcvMsgContent", "msgContent": {"type": kind, "text": text}},
        }
        if kind != "text":
            item["content"]["msgContent"]["text"] = ""
            item["file"] = {"fileId": 1, "fileName": text, "fileSize": mb * 1048576}
        stamp = datetime.fromtimestamp(now, timezone.utc).isoformat()
        case_id = None
        for i in range(1, count + 1):
            if data.get("different"):
                member["groupMemberId"] = i+1
            if kind=="text" and data.get("variations"):
                item["content"]["msgContent"]["text"]=text+" "+str(i)
            item["meta"] = {"itemId": i, "itemTs": stamp}
            case_id = await mod.ingest(entry, now) or case_id
        if case_id is None:
            return {"action": "Allow", "reason": "No matching rule."}
        case = mod.inbox.get(case_id)
        return {"action": case["plan"] or "Review", "reason": case["reason"], "matches": json.loads(case["matches"])}
    finally:
        mod.inbox.db.close()


def samples():
    inbox = Inbox()
    now = time.time()
    for gid, room, author, text, kind, why, count, age in [
        (1, "Coffee Club", "Felix", "Grab your free coffee sampler here → https://roastbox.example/deal",
         "flood", "Four identical link posts from Felix in 23 seconds.", 4, 120),
        (2, "Design Circle", "Maya", "Can we stop posting these mockups? They all look the same.",
         "report", "A member reported this comment for breaking the group rules.", 1, 480),
        (1, "Coffee Club", "Jules", "We’re running a grinder giveaway this week! Enter at https://millhouse.example/win",
         "link", "A giveaway and a link appear together. This could be a legitimate community post.", 1, 1020),
    ]:
        inbox.add({"groupId": gid, "localDisplayName": room},
                  {"groupMemberId": age, "localDisplayName": author},
                  text, list(range(age, age + count)), kind, why, now - age, planned=kind == "flood")
    inbox.db.execute("UPDATE cases SET report_id=1002 WHERE kind='report'")
    return inbox


def server_host(address, scheme):
    """Keep just the first host. Never return a connection string on failure."""
    prefix = scheme + "://"
    if not isinstance(address, str) or not address.startswith(prefix):
        return None
    authority = re.split(r"[/#?]", address[len(prefix):], maxsplit=1)[0]
    if scheme != "https":
        if authority.count("@") != 1:
            return None
        authority = authority.split("@", 1)[1]
    elif "@" in authority:
        return None
    host = authority.split(",", 1)[0].split(":", 1)[0]
    if len(host) <= 253 and re.fullmatch(r"[A-Za-z0-9.-]+", host):
        return host
    return None


def guard_servers(data, uid):
    """Project the SDK response to an explicit allowlist for the settings dialog."""
    unavailable = "Could not read Guard’s servers. Refresh and try again."
    if (not isinstance(data, dict) or data.get("type") != "userServers"
            or not isinstance(data.get("user"), dict) or type(data["user"].get("userId")) is not int
            or data["user"]["userId"] != uid or not isinstance(data.get("userServers"), list)):
        raise ReviewError(unavailable)
    rows = {"smpServers": [], "xftpServers": [], "chatRelays": []}
    for group in data["userServers"]:
        if not isinstance(group, dict):
            raise ReviewError(unavailable)
        operator = group.get("operator", {"enabled": True})
        if not isinstance(operator, dict) or type(operator.get("enabled")) is not bool:
            raise ReviewError(unavailable)
        for key, scheme in (("smpServers", "smp"), ("xftpServers", "xftp"), ("chatRelays", "https")):
            if not isinstance(group.get(key), list):
                raise ReviewError(unavailable)
            for server in group[key]:
                if not isinstance(server, dict) or type(server.get("deleted")) is not bool:
                    raise ReviewError(unavailable)
                if server["deleted"]:
                    continue
                if type(server.get("enabled")) is not bool:
                    raise ReviewError(unavailable)
                address = server.get("address" if scheme == "https" else "server")
                rows[key].append(dict(host=server_host(address, scheme),
                                      enabled=operator["enabled"] and server["enabled"],
                                      custom=server.get("preset") is False))
    return rows


class Rook:
    def __init__(self, folder, demo=True, *, demo_only=False):
        self.folder = folder
        self.demo_only = demo_only
        self.demo = demo or demo_only
        self.mode = "demo" if self.demo else "offline"
        self.lock = asyncio.Lock()
        self.shutdown = asyncio.Event()
        self.token = secrets.token_urlsafe(24)
        self.error = ""
        self.client = self.worker = self.uid = None
        self.contacts = {}
        self.link = ""
        self.profile_name = ""
        self.room_access = RoomAccess(self)
        self.reset_inbox()

    def reset_inbox(self):
        self.room_access.revoke()
        if hasattr(self, "mod"):
            self.mod.inbox.db.close()
        if self.demo:
            self.mod = Moderator(samples())
            self.mod.groups.update({1: {"name": "Coffee Club"}, 2: {"name": "Design Circle"}})
        else:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.mod = Moderator(Inbox(self.folder / "reviews.sqlite3"))
        self.groups = self.mod.groups
        self.members = Members(self.mod, self.demo)
        self.waits = self.mod.waits = PostingWait(self)
        self.replies = Replies(self.mod)
        self.daily, self.daily_error = None, ""
        self.control = GroupControl(self)
        self.raids = self.mod.raids = RaidProtection(self)
        self.desk = Desk(self)
        self.names = NameProtection(self)
        self.departed = []
        # Stale tabs must never act on a reused ID after switching databases.
        self.token = secrets.token_urlsafe(24)

    async def refresh(self):
        api = self.mod.api
        groups = await api.api_list_groups(self.uid)
        current = {g["groupId"]: group_details(g) for g in groups
                   if not g.get("useRelays") and not g.get("businessChat") and
                   g["membership"]["memberStatus"] not in {"removed", "left", "deleted", "rejected"}}
        self.departed = [dict(id=g["groupId"],name=group_details(g)["name"]) for g in groups
                         if not g.get("useRelays") and not g.get("businessChat")
                         and g["membership"]["memberStatus"] in ("removed","left","deleted","rejected")]
        self.groups.clear()
        self.groups.update(current)
        self.room_access.expire()
        for gid, group in current.items():
            if not group["eligible"]:
                self.room_access.revoke(gid)
        for gid in list(self.mod.live):
            if (not self.groups.get(gid, {}).get("eligible") or
                    role_issue(self.groups[gid]["role"],rule_role(self.mod.rules.get(gid)[0]))):
                self.mod.disarm(gid)
        for gid in list(self.replies.on):
            group = current.get(gid, {})
            if group.get("status") not in ACTIVE or group.get("role") not in SPEAKERS:
                self.replies.stop(gid)
        contacts = await api.api_list_contacts(self.uid)
        self.contacts = {c["contactId"]: c["localDisplayName"] for c in contacts
                         if c.get("contactStatus", "active") == "active" and not c.get("isUser")}
        if self.mod.recipient not in self.contacts:
            self.mod.recipient = self.daily = None

    async def receive(self):
        # Set the name and picture only for new profiles. Keep the original database prefix.
        bot = Bot(profile=BotProfile(display_name="Vena Guard", image=GUARD_IMAGE, short_descr=SOURCE_OFFER),
                  db=SqliteDb(str(self.folder / "scout")),
                  update_profile=False,
                  create_address=False, update_address=False, auto_accept=False, log_contacts=False)
        self.client = bot
        for tag in GROUP_EVENTS | {"newChatItems", "groupChatItemsDeleted", "chatItemsDeleted",
                                   "joinedGroupMember", "memberAcceptedByOther", "memberBlockedForAll",
                                   "groupMemberUpdated","connectedToGroupMember"}:
            bot.on_event(tag)(self.dispatch)
        try:
            async with bot:
                async with self.lock:
                    self.mod.api = bot.api
                    user = await bot.api.api_get_active_user()
                    self.uid = user["userId"]
                    self.profile_name = user["profile"]["displayName"]
                    await self.refresh()
                    self.mode = "preview"
                    await self.names.refresh()
                await bot.serve_forever()
        except Exception as exc:
            LOG.error("SimpleX stopped (%s)", type(exc).__name__)
            self.error = "SimpleX could not stay connected. Check the SDK installation and network, then retry."
        finally:
            async with self.lock:
                self.mode = "offline"
                self.mod.api = self.client = self.mod.recipient = None
                self.mod.live.clear()
                self.mod.live_session.clear()
                self.room_access.revoke()
                self.mod.before_live.clear()
                self.mod.rename_waits.clear()
                self.replies.reset()
                self.daily = None
                self.mod.recent.clear()
                self.mod.rules.rates.clear()
                self.mod.rules.campaigns.clear()
                self.mod.rules.joins.clear()
                self.raids.notices.clear()
                self.link = ""
                self.profile_name = ""
                self.contacts.clear()
                self.groups.clear()
                self.departed = []

    async def dispatch(self, event):
        async with self.lock:
            try:
                await self.event(event)
            except Exception as exc:
                self.error = "An event could not be processed. Check SimpleX and refresh the group list."
                LOG.warning("Event %s failed (%s)", event.get("type"), type(exc).__name__)

    async def event(self, event):
        if event.get("user", {}).get("userId", self.uid) != self.uid:
            return
        kind = event["type"]
        if kind == "newChatItems":
            for entry in event["chatItems"]:
                change = entry["chatItem"].get("content", {}).get("rcvGroupEvent") or {}
                if change.get("type") == "userRole" and entry["chatInfo"]["type"] == "group":
                    await self.refresh_role(entry["chatInfo"]["groupInfo"]["groupId"])
                    continue
                if change:
                    if change.get("type") == "memberRole" and entry["chatInfo"]["type"] == "group":
                        actor = entry["chatItem"].get("chatDir", {}).get("groupMember", {})
                        self.waits.role_event(entry["chatInfo"]["groupInfo"], change.get("groupMemberId"),
                                              actor.get("groupMemberId"))
                    if change.get("type") in ("memberAdded", "memberAccepted"):
                        await self.mod.ingest(entry)
                        await self.names.event(entry)
                        continue
                    await self.names.event(entry)
                await self.mod.ingest(entry)
                sender = entry["chatItem"].get("chatDir", {}).get("groupMember") or {}
                if sender and self.waits.restricted(sender.get("groupId"), sender, timestamp(entry["chatItem"]["meta"])):
                    continue
                await self.replies.handle(entry)
        elif kind in {"joinedGroupMember", "memberAcceptedByOther", "memberBlockedForAll"}:
            member, gid = event["member"], event["groupInfo"]["groupId"]
            if member["groupId"] != gid:
                return
            if kind == "memberBlockedForAll":
                self.members.external_change(gid, member)
            else:
                # The member record may have been created long before the invitation was accepted.
                await self.mod.joined(event["groupInfo"],member["groupMemberId"],time.time(),member=member)
                await self.names.joined(gid, member)
        elif kind == "connectedToGroupMember":
            self.waits.connected(event["member"])
        elif kind == "groupMemberUpdated":
            await self.names.renamed(event["groupInfo"], event["fromMember"], event["toMember"])
        elif kind == "memberRole":
            self.waits.role_event(event["groupInfo"], (event.get("member") or {}).get("groupMemberId"),
                                  (event.get("byMember") or {}).get("groupMemberId"))
            await self.refresh_role(event["groupInfo"]["groupId"])
        elif kind in GROUP_EVENTS:
            if kind=="groupUpdated":
                self.raids.group_updated(event)
            if kind in ("deletedMember","leftMember") and event.get("groupInfo"):
                gone = event.get("deletedMember") or event.get("member") or {}
                self.waits.finish(event["groupInfo"]["groupId"], gone.get("groupMemberId"))
            if kind == "contactConnected":
                self.link = ""
            await self.refresh()
            if kind in ("userJoinedGroup", "leftMember", "deletedMemberUser", "deletedMember") and event.get("groupInfo"):
                await self.names.scan(event["groupInfo"]["groupId"])
        elif kind in {"groupChatItemsDeleted", "chatItemsDeleted"}:
            if kind == "groupChatItemsDeleted":
                targets = [(event["groupInfo"]["groupId"], event["chatItemIDs"])]
            else:
                items = [d["deletedChatItem"] for d in event["chatItemDeletions"]]
                targets = [(a["chatInfo"]["groupInfo"]["groupId"], [a["chatItem"]["meta"]["itemId"]])
                           for a in items if a["chatInfo"]["type"] == "group"]
            for gid, ids in targets:
                for case in self.mod.inbox.matching(gid, ids):
                    if case["status"] == "pending":
                        self.mod.inbox.update(case["id"], "pending", "A message was deleted in SimpleX. Check the group.")

    async def refresh_role(self, gid):
        try:
            await self.refresh()
            await self.names.scan(gid)
        except Exception:
            self.mod.disarm(gid)
            self.replies.stop(gid)
            raise

    def digest(self, now):
        db=self.mod.inbox.db
        since=now-86400
        cases=db.execute("""SELECT count(*),coalesce(sum(status='pending'),0),
            coalesce(sum(status IN ('removed','automatic')),0) FROM cases WHERE created>=?""",(since,)).fetchone()
        actions=dict(db.execute("""SELECT action,count(*) FROM member_history
            WHERE stamp>=? GROUP BY action""",(since,)))
        return (f"Vena Guard · Last 24 hours · All groups\n"
                f"New reviews: {cases[0]} · Still pending: {cases[1]} · Removed: {cases[2]}\n"
                f"Warnings: {actions.get('warn',0)} · Posting bans: {actions.get('ban',0)} · "
                f"Raid protection activations: {actions.get('raid',0)}")

    def schedule(self,hour):
        now=datetime.now()
        due=now.replace(hour=hour,minute=0,second=0,microsecond=0)
        if due<=now:
            due+=timedelta(days=1)
        self.daily=(hour,self.mod.recipient,due.timestamp())

    async def send_digest(self):
        if not self.daily or time.time()<self.daily[2]:
            return
        hour,recipient,_=self.daily
        if not self.mod.api or recipient!=self.mod.recipient or recipient not in self.contacts:
            self.daily=None
            return
        self.schedule(hour)  # Do not retry an unconfirmed send.
        try:
            await self.mod.api.api_send_text_message(["direct",recipient],self.digest(time.time()))
            self.daily_error=""
        except Exception:
            self.daily_error="Daily summary unconfirmed. Check private alerts."

    def state(self):
        cases, events = self.members.activity(self.names.cases(activity=True))
        policies = {}
        for gid in self.groups:
            config, revision = self.mod.rules.get(gid)
            policies[gid] = {"config": config, "revision": revision, "nameExceptions": self.names.exceptions(gid),
                             "nameError": self.names.errors.get(gid, ""), "stepRules": escalation_rules(config)}
        return {"token": self.token, "mode": self.mode, "demoOnly": self.demo_only, "error": self.error or self.mod.alert_error or self.daily_error,
                "profileName": self.profile_name, "waiting": self.waits.state(),
                "stepFields": {key:field for key,(field,_) in STEP_RULES.items()},
                "stepLabels": {key:label for key,(_,label) in STEP_RULES.items()},
                "version": VERSION, "sourceUrl": SOURCE_URL,
                "daily":self.daily[0] if self.daily else None,
                "departed":self.departed, "desk":True, "requires": REQUIRED_ROLES, "policies": policies, "people": self.members.stats(), "events": events,
                "cases": cases, "groups": [
                    dict(g, id=gid, live=gid in self.mod.live, protection=self.raids.state(gid),
                         replies=gid in self.replies.on, replyError=self.replies.errors.get(gid,"")) for gid, g in self.groups.items()],
                "link": self.link, "recipient": self.mod.recipient,
                "contacts": [{"id": cid, "name": name} for cid, name in self.contacts.items()]}

    def connect(self):
        if self.demo_only:
            raise ReviewError("This demo is isolated from SimpleX.")
        if self.worker and not self.worker.done():
            raise ReviewError("SimpleX is already running.")
        if self.demo:
            self.demo = False
            self.reset_inbox()
        self.mode, self.error = "starting", ""
        self.worker = asyncio.create_task(self.receive())

    async def action(self, data):
        op, ident = data.get("op"), data.get("id")
        if op == "quit" and data.get("confirm") is True:
            self.room_access.revoke()
            self.mod.live.clear()
            self.mod.live_session.clear()
            self.mod.before_live.clear()
            self.mod.rename_waits.clear()
            self.mod.recipient = None
            self.replies.reset()
            self.daily=None
            self.shutdown.set()
        elif op == "connect":
            self.connect()
        elif op == "guardServers":
            if (self.demo or self.mode != "preview" or self.mod.api is None
                    or type(self.uid) is not int or self.uid <= 0):
                raise ReviewError("Connect Guard to SimpleX first.")
            uid = self.uid
            try:
                data = await self.mod.api.send_chat_cmd(f"/_servers {uid}")
            except Exception:
                raise ReviewError("Could not read Guard’s servers. Refresh and try again.") from None
            return guard_servers(data, uid)
        elif op == "reset" and self.demo:
            self.reset_inbox()
        elif op=="digestPreview":
            return {"text":self.digest(time.time())}
        elif op=="daily":
            hour=data.get("hour")
            if hour is None:
                self.daily=None
            elif (self.mode=="preview" and data.get("confirm") is True and ident==self.mod.recipient
                  and ident in self.contacts and type(hour) is int and 0<=hour<=23):
                self.schedule(hour)
            else:
                raise ReviewError("Confirm the private alert contact and delivery time.")
            self.daily_error=""
        elif op=="testEscalation" and ident in self.groups:
            config, revision = self.mod.rules.get(ident)
            if data.get("revision")!=revision:
                raise ReviewError("Rules changed. Reopen Escalation.")
            draft = data.get("draft")
            if not isinstance(draft,dict) or draft.keys()-{"escalation_mode","escalation_steps","offense_days","offense_seconds",
                                                         "escalation_skip","escalation_warn","escalation_custom"}:
                raise ReviewError("Check the escalation settings.")
            return simulate_escalation({**config,**draft},data.get("scenario"),data.get("source"),data.get("other"))
        elif op in ("raidStart","raidEnd"):
            await self.raids.action(ident, data)
        elif op == "allowPosting":
            await self.waits.allow(ident, data)
        elif op == "deskRead":
            return await self.desk.read(ident,data)
        elif op == "deskApply":
            await self.desk.apply(ident,data)
        elif op == "setupGroup":
            return await self.desk.setup(data)
        elif op == "newGroup":
            await self.control.create(data)
        elif op in {"replies","replySave","replyOn","replyOff","replyTest"}:
            if op!="replyOff" and (ident not in self.groups or (not self.demo and self.groups[ident].get("status") not in ACTIVE)):
                raise ReviewError("Join the group first.")
            return await self.replies.action(ident,data,self.demo)
        elif op == "nameDecision":
            await self.names.decide(ident, data)
        elif op in {"rules", "simulate", "roster", "member", "groupRead", "groupApply", "memberFile", "memberSave", "revokeName"}:
            if ident not in self.groups or (not self.demo and self.groups[ident].get("status") not in ACTIVE):
                raise ReviewError("Join the group first.")
            if op in ("memberFile","memberSave"):
                return await self.members.file(ident,data)
            if op in ("groupRead","groupApply"):
                return await self.control.handle(ident, data)
            if op == "revokeName":
                await self.names.revoke(ident, data)
            elif op == "rules":
                config=data.get("config")
                if not isinstance(config,dict):
                    raise ReviewError("Check the rules.")
                if ident in self.mod.live:
                    if data.get("confirm") is not True:
                        raise ReviewError("Confirm rule changes for this live group.")
                    await self.mod.checked_group(ident, rule_role(validate(config)))
                elif data.get("confirm") is True:
                    raise ReviewError("Live is off. Reopen the rule to save it in Preview.")
                previous = self.mod.rules.get(ident)[0]
                self.mod.rules.save(ident, config, data.get("revision"))
                self.members.age(time.time())
                self.mod.reset_window(ident)
                if ident in self.mod.live:
                    self.mod.start_live_window(ident)
                if any(previous[key] != self.mod.rules.get(ident)[0][key] for key in NAME_RULES):
                    self.mod.cancel_rename(ident)
                    await self.names.scan(ident)
            elif op == "simulate":
                if data.get("kind") == "name":
                    return await self.names.test(ident, data.get("text"))
                return await simulate(self.mod.rules.get(ident)[0], data)
            elif op == "roster":
                return await self.members.roster(ident)
            else:
                await self.members.act(ident, data)
        elif op in {"keep", "remove", "reopen"}:
            row = self.mod.inbox.get(ident)
            if row["revision"] != data.get("version"):
                raise ReviewError("This review changed. Close this window and check the latest message.")
            if op == "reopen" and row["status"] == "kept":
                self.mod.inbox.update(ident, "pending", row["error"])
            elif row["status"] != "pending" or op == "reopen":
                raise ReviewError("This item has already changed. Refresh the inbox.")
            elif op == "keep":
                if row["kind"] in NAME_CASES:
                    self.mod.cancel_rename(row["gid"], row["mid"])
                self.mod.inbox.update(ident, "kept", row["error"])
            elif row["kind"] in NAME_CASES:
                raise ReviewError("Open the name review to take action.")
            elif data.get("confirm") is not True:
                raise ReviewError("Confirm the removal first.")
            elif self.demo:
                self.mod.inbox.update(ident, "removed")
            else:
                if type(data.get("fullDelete")) is not bool:
                    raise ReviewError("Refresh Vena and check the deletion setting first.")
                await self.mod.remove(ident, expected_delete=data.get("fullDelete"))
        elif self.mode != "preview":
            raise ReviewError("Start SimpleX first.")
        elif op == "refresh":
            await self.refresh()
            await self.names.refresh()
            self.error = ""
        elif op == "invite":
            self.link = await self.mod.api.api_create_link(self.uid)
        elif op == "join" and self.groups.get(ident, {}).get("status") == "invited":
            await self.mod.api.api_join_group(ident)
            await self.refresh()
            await self.names.scan(ident)
        elif op == "alerts":
            if ident is not None and (ident not in self.contacts or data.get("confirm") is not True):
                raise ReviewError("Select a connected SimpleX contact and confirm.")
            if self.mod.recipient!=ident:
                self.daily,self.daily_error=None,""
            self.mod.recipient = ident
            self.mod.next_alert = 0
            self.mod.alert_error = ""
        elif op == "enable" and data.get("confirm") is True:
            if data.get("revision") != self.mod.rules.get(ident)[1]:
                raise ReviewError("Rules changed. Check them before enabling Live.")
            await self.refresh()
            group = self.groups.get(ident)
            if not group or group["status"] not in ACTIVE:
                raise ReviewError("Join the group first.")
            await self.names.scan(ident)
            if ident in self.names.errors:
                raise ReviewError(self.names.errors[ident])
            issue = role_issue(self.groups[ident]["role"],rule_role(self.mod.rules.get(ident)[0]))
            if issue:
                raise ReviewError(issue)
            self.mod.arm(ident)
            await self.raids.tick()
            await self.waits.tick()
            await self.members.expire()
            if self.names.has_blocks(ident):
                await self.names.scan(ident)
        elif op == "disable":
            if ident in self.mod.live and self.raids.get(ident):
                await self.raids.end(ident)
                await self.waits.tick()
            self.mod.disarm(ident)
        else:
            raise ReviewError("Action unavailable. Refresh and try again.")

    async def close(self):
        if self.worker and not self.worker.done():
            if self.client:
                self.client.stop()
            with suppress(asyncio.CancelledError, TimeoutError):
                await asyncio.wait_for(self.worker, 4)
        self.mod.inbox.db.close()


def make_app(rook, port, access=None, *, require_chat=False):
    access = access or Access(port)

    @web.middleware
    async def local(request, handler):
        response = await access.gate(request, handler)
        response.headers.update({
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'",
            "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
        })
        return response

    async def static(request):
        response = web.FileResponse(ROOT / "web" / (request.path[1:] or "index.html"))
        if request.path.endswith(".webmanifest"):
            response.content_type = "application/manifest+json"
        return response

    async def license_text(request):
        return web.Response(text=(ROOT / "LICENSE").read_text(encoding="utf-8"), content_type="text/plain")

    async def state(request):
        zone = datetime.now().astimezone().strftime("UTC%z")
        return web.json_response(dict(rook.state(), access=access.describe(request), roomAccess=not request.secure,
                                      timeZone=zone[:-2] + ":" + zone[-2:]))

    async def health(request):
        # A hosted Guard can serve HTTP even when it cannot open its store.
        # Report readiness without returning any profile or error details.
        if require_chat and (rook.mode != "preview" or rook.mod.api is None):
            return web.Response(status=503, text="Unavailable")
        return web.Response(text="OK")

    async def thumbnail(request):
        # Read only the small image preview already delivered by SimpleX.
        async with rook.lock:
            try:
                case = rook.mod.inbox.get(int(request.match_info["id"]))
                if not rook.mod.api or case["media"] != "image":
                    raise web.HTTPNotFound()
                chat = await rook.mod.api.api_get_chat("group", case["gid"], 200)
                item_id = json.loads(case["targets"])[0]
                item = next(i for i in chat["chatItems"] if i["meta"]["itemId"] == item_id)
                content = received(item)
                if (not content or content["type"] != "image" or chat["chatInfo"]["groupInfo"]["groupId"] != case["gid"]
                        or item["chatDir"]["groupMember"]["groupMemberId"] != case["mid"]
                        or fingerprint(signature(item)) != case["digest"]):
                    raise web.HTTPNotFound()
                encoded = content["image"].split(",", 1)[-1]
                if len(encoded) > 500000:
                    raise web.HTTPNotFound()
                raw = base64.b64decode(encoded, validate=True)
                for magic, mime in ((b"\xff\xd8\xff","image/jpeg"), (b"\x89PNG\r\n\x1a\n","image/png")):
                    if raw.startswith(magic):
                        return web.Response(body=raw, content_type=mime)
            except Exception:
                pass
            raise web.HTTPNotFound()

    async def action(request):
        if request.content_type != "application/json":
            raise web.HTTPBadRequest()
        try:
            data = await request.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(data, dict) or (data.get("id") is not None and type(data["id"]) is not int):
            raise web.HTTPBadRequest()
        async with rook.lock:
            # Access may have been revoked while this action was waiting.
            if not access.authorized(request):
                return web.json_response({"message": "Sign in again."}, status=401)
            token = request.headers.get("X-Rook", request.headers.get("X-Scout", ""))
            if not token.isascii() or not secrets.compare_digest(token, rook.token):
                return web.json_response({"message": "Session changed. Refresh this page."}, status=403)
            op = data.get("op")
            if access.container and op == "quit":
                return web.json_response({"message": "Stop Vena with Docker Compose."}, status=403)
            if request.secure and op in ("quit", "pairDevice", "revokeDevices", "pairRoom", "revokeRoom"):
                return web.json_response({"message":"Use the local Vena window."}, status=403)
            if op in ("pairDevice", "revokeDevices"):
                if not access.origin:
                    raise web.HTTPForbidden()
                if op == "pairDevice":
                    return web.json_response({"result": access.pair()})
                if data.get("confirm") is not True:
                    raise web.HTTPBadRequest()
                access.revoke()
                rook.room_access.revoke()
                return web.json_response({"result":True})
            try:
                if op in ("pairRoom", "revokeRoom"):
                    return web.json_response({"result": await rook.room_access.manage(data, access)})
                result = await rook.action(data)
            except ReviewError as exc:
                return web.json_response({"message": str(exc)}, status=409)
            except Exception as exc:
                LOG.warning("SimpleX operation failed (%s)", type(exc).__name__)
                return web.json_response({"message": "SimpleX could not complete that action. Refresh and check the group."}, status=502)
            if result is not None:
                return web.json_response({"result":result})
            return await state(request)

    async def prune():
        next_prune = 0
        next_names = time.monotonic() + 300
        while True:
            await asyncio.sleep(5)
            async with rook.lock:
                if time.monotonic() >= next_prune:
                    rook.room_access.expire()
                    rook.mod.prune()
                    rook.waits.prune(time.time())
                    rook.mod.inbox.db.execute("DELETE FROM member_history WHERE stamp < ?", (time.time()-604800,))
                    next_prune = time.monotonic() + 60
                await rook.members.expire()
                await rook.raids.tick()
                await rook.waits.tick()
                await rook.names.tick()
                await rook.send_digest()
                if rook.mode == "preview" and time.monotonic() >= next_names:
                    await rook.names.refresh()
                    next_names = time.monotonic() + 300

    async def lifecycle(app):
        task = asyncio.create_task(prune())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await rook.close()

    app = web.Application(middlewares=[local], client_max_size=650000)
    app.cleanup_ctx.append(lifecycle)
    for route in ["/", "/rook.css", "/rook.js", "/controls.js", "/tools.js", "/groups.js", "/desk.js",
                  "/rook.svg", "/login.js", "/app.webmanifest", "/icon-192.png", "/icon-512.png", "/sw.js", "/offline.html"]:
        app.router.add_get(route, static)
    app.router.add_get("/LICENSE", license_text)
    app.router.add_get("/health", health)
    app.router.add_get("/api/state", state)
    app.router.add_get(r"/api/thumbnail/{id:\d+}", thumbnail)
    app.router.add_post("/api/action", action)
    app.router.add_post("/api/room", rook.room_access.endpoint)
    return app


def can_reopen(options, state):
    """A demo request must never hand the browser a connected workspace."""
    if not isinstance(state, dict) or not state.get("token") or "demoOnly" not in state:
        return False
    if options.demo_only:
        return state["demoOnly"] is True and state.get("mode") == "demo"
    if state["demoOnly"]:
        return False
    if options.demo:
        return state.get("mode") == "demo"
    if options.connect:
        return state.get("mode") == "preview"
    return state.get("mode") in {"demo", "starting", "offline", "preview"}


async def run(options):
    import webbrowser
    from aiohttp import ClientConnectorError, ClientError, ClientSession

    access, tls = Access.configure(options)
    url = access.local + "/"
    if options.open:
        try:
            async with ClientSession() as session:
                async with session.get(url+"api/state", allow_redirects=False, timeout=2) as res:
                    if tls or res.status != 200 or not can_reopen(options, await res.json()):
                        raise SystemExit(f"Port {options.port} is in use. Close the other instance or choose another --port.")
                    webbrowser.open(url)
                    return
        except ClientConnectorError:
            pass
        except (TimeoutError, ValueError, ClientError) as exc:
            raise SystemExit(f"Could not check port {options.port}. Try another --port.") from exc
    folder = getattr(options, "data_dir", None) or STATE
    demo = options.demo or (not options.connect and not (folder / "reviews.sqlite3").exists())
    rook = Rook(folder, demo, demo_only=options.demo_only)
    runner = web.AppRunner(make_app(rook, options.port, access,
                                    require_chat=access.container and options.connect), access_log=None)
    await runner.setup()
    try:
        try:
            bind = "0.0.0.0" if access.container else "127.0.0.1"
            await web.TCPSite(runner, bind, options.port).start()
            if tls:
                await web.TCPSite(runner, "0.0.0.0", URL(access.origin).port, ssl_context=tls).start()
                print(f"Remote access: {access.origin} · Pair in local Settings", flush=True)
        except OSError as exc:
            raise SystemExit(f"Cannot listen on {url} Try another --port.") from exc
        print(f"Vena is running at {url}", flush=True)
        if options.connect:
            rook.connect()
        if options.open:
            webbrowser.open(url)
        with suppress(NotImplementedError):
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, rook.shutdown.set)
        await rook.shutdown.wait()
    finally:
        await runner.cleanup()


def main(*, desktop=True):
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="version", version="Vena " + VERSION)
    parser.add_argument("--check-runtime", action="store_true", help="Load the SimpleX library without connecting")
    parser.add_argument("--data-dir", type=Path, help="Private profile folder (overrides ROOK_DATA_DIR)")
    parser.add_argument("--remote-url", help="Opt in to a second listener, e.g. https://rook.example:8443")
    parser.add_argument("--tls-cert", type=Path, help="PEM certificate chain for remote access")
    parser.add_argument("--tls-key", type=Path, help="PEM private key for remote access")
    parser.add_argument("--pair-local", action="store_true", help="Generate a one-time code inside the running container")
    parser.add_argument("--port", type=int, default=18473)
    browser = parser.add_mutually_exclusive_group()
    browser.add_argument("--open", action="store_true", default=desktop, help="Open the default browser")
    browser.add_argument("--headless", dest="open", action="store_false", help="Run without opening the browser")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--connect", action="store_true", help="Start SimpleX in preview mode")
    mode.add_argument("--demo", action="store_true", help="Use isolated sample data even after setup")
    mode.add_argument("--demo-only", action="store_true", help="In-memory sample groups with SimpleX disabled")
    options = parser.parse_args()
    if options.pair_local:
        if os.environ.get("ROOK_CONTAINER") != "1":
            parser.error("--pair-local is only for the running Vena container.")
        print(issue_local_code(Path("/tmp/rook-local.code")))
        return
    if options.check_runtime:
        check_runtime()
        return
    if not 1 <= options.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    if options.data_dir:
        options.data_dir = options.data_dir.expanduser().resolve()
    with suppress(KeyboardInterrupt):
        asyncio.run(run(options))


if __name__ == "__main__":
    main(desktop=False)
