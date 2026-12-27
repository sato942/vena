# SPDX-License-Identifier: AGPL-3.0-only
"""Group moderation rules and a local, short-lived review inbox."""

from collections import deque
from datetime import datetime
import hashlib
import json
import re
import sqlite3
import time

from rules import (ATTACHMENTS, POSTS, REMOVALS, RULE_KEYS, Match, Rules,
                   ReviewError, counts_for_escalation, description, plan, signature)

WINDOW = 30  # A new post must still be fresh to trigger a Live action.
BURST_SECONDS = 30
# These are Vena's minimum roles. Even a local strike requires an armed group.
ROLE_LEVEL = {"moderator": 1, "admin": 2, "owner": 3}
REQUIRED_ROLES = {
    "live": "moderator", "reports": "moderator", "remove": "moderator",
    "warn": "moderator", "strike": "moderator", "undo": "moderator",
    "unwarn": "moderator", "resetSteps": "moderator",
    "ban": "moderator", "lift": "moderator",
    "approve": "moderator", "hide": "moderator", "block": "moderator",
    "local": "moderator", "alias": "moderator", "retention": "moderator",
    "tags": "moderator", "appearance": "moderator", "clear": "moderator", "leave": "moderator",
    "invite": "admin", "link": "admin", "shortLink": "admin", "revoke": "admin", "role": "admin", "kick": "admin",
    "profile": "owner", "permissions": "owner", "admission": "owner", "advanced": "owner",
    "delete": "owner",
}
ORDINARY = {"member", "author", "observer"}
ACTIVE = {"connected", "complete", "creator", "announced"}
URL = re.compile(r"https?://[\w.-]+\.\w+", re.I)
LURE = re.compile(
    r"\b(?:claim (?:your |a )?(?:reward|prize|bonus)|free (?:crypto|tokens|gift)|"
    r"guaranteed (?:profit|returns)|verify your (?:account|wallet)|double your money|"
    r"limited.time offer|giveaway)\b", re.I
)


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def label(member):
    return member.get("localDisplayName") or member.get("memberProfile", {}).get("displayName") or "Unknown member"


def group_name(group):
    return group.get("localDisplayName") or group["groupProfile"]["displayName"]


def role_issue(role, feature):
    required = REQUIRED_ROLES.get(feature)
    if required not in ROLE_LEVEL:
        return "This action is unavailable."
    if ROLE_LEVEL.get(role, 0) < ROLE_LEVEL[required]:
        current = (role or "unknown").capitalize()
        return f"Vena’s role is {current}. Assign {required.capitalize()} in SimpleX, then refresh."
    return ""


def full_delete(group):
    pref = group.get("fullGroupPreferences", {}).get("fullDelete", {})
    rank = ROLE_LEVEL.get(group["membership"].get("memberRole"), 0)
    return pref.get("enable") == "on" and rank >= ROLE_LEVEL.get(pref.get("role"), 0)


def group_details(group):
    own = group["membership"]
    role, status = own.get("memberRole"), own.get("memberStatus")
    return {"name": group_name(group), "role": role, "status": status,
            "fullDelete": full_delete(group), "eligible": status in ACTIVE and not role_issue(role, "live")}


def received(item):
    if item.get("chatDir", {}).get("type") != "groupRcv":
        return None
    if item.get("content", {}).get("type") != "rcvMsgContent" or item["meta"].get("itemDeleted"):
        return None
    return item["content"]["msgContent"]


def timestamp(meta):
    try:
        return datetime.fromisoformat(meta["itemTs"]).timestamp()
    except (ValueError, TypeError, KeyError):
        return 0


class Inbox:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT, gid INTEGER, room TEXT, mid INTEGER,
                author TEXT, body TEXT, digest TEXT, targets TEXT, kind TEXT, reason TEXT,
                created REAL, changed REAL, status TEXT DEFAULT 'pending', error TEXT DEFAULT '',
                revision INTEGER NOT NULL DEFAULT 1
            )
        """)
        self.db.execute("CREATE INDEX IF NOT EXISTS group_cases ON cases(gid,mid)")
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(cases)")}
        if "planned" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN planned INTEGER DEFAULT 0")
        if "plan" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN plan TEXT DEFAULT ''")
        if "report_id" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN report_id INTEGER")
        if "media" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN media TEXT DEFAULT ''")
        if "matches" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN matches TEXT NOT NULL DEFAULT '[]'")
        if "notice_at" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN notice_at REAL")
        if "burst_id" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN burst_id INTEGER")
        self.prune()

    def prune(self):
        self.db.execute("DELETE FROM cases WHERE changed < ?", (time.time() - 7 * 86400,))

    def get(self, case_id):
        row = self.db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if row is None:
            raise ReviewError("This review is no longer available.")
        return row

    def matching(self, gid, ids):
        return self.db.execute("""
            SELECT * FROM cases WHERE gid=? AND EXISTS (
                SELECT 1 FROM json_each(cases.targets) WHERE value IN (SELECT value FROM json_each(?))
            )
        """, (gid, json.dumps(ids))).fetchall()

    def add(self, group, member, text, ids, kind, reason, now, error="", *, item=None, planned=False, plan="", matches=()):
        preview = text if len(text) <= 1200 else text[:1199] + "…"
        cur = self.db.execute("""
            INSERT INTO cases (gid,room,mid,author,body,digest,targets,kind,reason,created,changed,error,planned,plan,media,matches)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (group["groupId"], group_name(group), member.get("groupMemberId"), label(member),
              preview, fingerprint(signature(item) if item else text), json.dumps(ids), kind, reason,
              now, now, error, int(planned), plan, item["content"]["msgContent"]["type"] if item else "",
              json.dumps(matches)))
        return cur.lastrowid

    def record_post(self, group, member, item, ids, hits, config, now):
        """Store one decision. A winning repeat rule can absorb earlier reviews of those copies."""
        hit = hits[0]
        matches = [h.summary(config) for h in hits]
        reason = "\n".join(dict.fromkeys(h.reason for h in hits))
        planned = hit.action in REMOVALS
        outcome = plan(config, hit.action, kind=hit.kind)
        if counts_for_escalation(config, hit.source or hit.kind, hit.action):
            outcome = "Keep message · Escalate in Live" if hit.action == "warn" else "Remove · Escalate in Live"
        pending, protected = [], set()
        for row in self.matching(group["groupId"], ids):
            targets = json.loads(row["targets"])
            if item["meta"]["itemId"] in targets:
                return None  # Already received, including a decided or unconfirmed case.
            if (row["status"] != "pending" or row["error"] or row["kind"] == "report"
                    or not all(m in matches for m in json.loads(row["matches"]))):
                protected.update(targets)
            else:
                pending.append((row["id"], targets))
        ids = [iid for iid in ids if iid not in protected]
        if not pending:
            case_id = self.add(group, member, description(item) or item["content"]["msgContent"]["type"],
                               ids, hit.kind, reason, now, item=item, planned=planned, plan=outcome, matches=matches)
            return case_id, True

        # A burst may contain several pending single-post reviews. Merge them atomically
        # and invalidate any confirmation the moderator opened before this post arrived.
        case_id = pending[0][0]
        older = [i for _, targets in pending for i in targets if i not in ids and i not in protected]
        combined = list(dict.fromkeys(older + ids))
        self.db.execute("BEGIN")
        try:
            self.db.execute("""UPDATE cases SET targets=?,kind=?,reason=?,changed=?,planned=?,
                            plan=?,matches=?,revision=revision+1 WHERE id=?""",
                            (json.dumps(combined), hit.kind, reason, now, planned, outcome, json.dumps(matches), case_id))
            self.db.executemany("DELETE FROM cases WHERE id=?", [(i,) for i, _ in pending[1:]])
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return case_id, False

    def update(self, case_id, status, error=""):
        self.db.execute("UPDATE cases SET status=?,changed=?,error=?,revision=revision+1 WHERE id=?",
                        (status, time.time(), error, case_id))

    def finish_post(self, row, status):
        """Keep individual targets for duplicate checks. Only Activity groups these cases."""
        now = time.time()
        since = now - BURST_SECONDS
        # Anchor a burst to its first post, or to its warning/strike if that came later.
        # Suppressed posts must not keep extending the cooldown.
        prior = self.db.execute("""SELECT burst_id FROM cases WHERE gid=? AND mid=? AND burst_id IS NOT NULL
            AND ((id=burst_id AND changed>?) OR notice_at>?) ORDER BY changed DESC LIMIT 1""",
            (row["gid"], row["mid"], since, since)).fetchone()
        self.db.execute("UPDATE cases SET status=?,burst_id=?,changed=?,error='',revision=revision+1 WHERE id=?",
                        (status, prior[0] if prior else row["id"], now, row["id"]))

    def reconcile(self, gid, deleted, archived=()):
        """Only close a case when its last original or its own report is gone."""
        deleted, archived = set(deleted), set(archived)
        for row in self.db.execute("SELECT id,targets,report_id FROM cases WHERE gid=? AND status='pending'",(gid,)).fetchall():
            targets = json.loads(row["targets"])
            left = [i for i in targets if i not in deleted]
            if len(left) < len(targets):
                if left:
                    self.db.execute("UPDATE cases SET targets=?,revision=revision+1,changed=? WHERE id=?",
                                    (json.dumps(left),time.time(),row["id"]))
                else:
                    self.update(row["id"],"removed")
            elif row["report_id"] and row["report_id"] in archived:
                self.update(row["id"],"kept")

    def list(self, *, activity=False):
        rows = self.db.execute("""
            SELECT id,gid,mid,room,author,body,kind,reason,created,changed,status,error,revision,planned,plan,media,report_id,matches,burst_id,
                   json_array_length(targets) AS copies,mid IS NOT NULL AS identified
            FROM cases WHERE status != 'handled' OR (? AND burst_id IS NOT NULL) ORDER BY changed DESC,id DESC
        """, (activity,))
        return [dict(row, matches=json.loads(row["matches"])) for row in rows]


class Moderator:
    def __init__(self, inbox):
        self.inbox = inbox
        self.rules = Rules(inbox.db)
        self.groups = {}
        self.live = {}  # group ID -> arm time. Never persisted.
        self.live_session = {}  # A confirmation belongs to exactly one Live window.
        self.before_live = {}  # Arrivals already known when the clock ties or moves back.
        self.rename_waits = {}  # (group, member) -> (case, deadline), only during this Live session
        self.recent = {}
        self.members = None
        self.waits = None
        self.raids = None
        self.api = None
        self.recipient = None
        self.next_alert = 0
        self.alert_error = ""

    def cancel_rename(self, gid, mid=None):
        for key in list(self.rename_waits):
            if key[0] == gid and (mid is None or mid == key[1]):
                del self.rename_waits[key]

    def disarm(self, gid):
        self.cancel_rename(gid)
        self.live.pop(gid, None)
        self.live_session.pop(gid, None)
        self.before_live.pop(gid, None)
        self.reset_window(gid)

    def reset_window(self, gid, mid=None):
        self.rules.reset(gid,mid)
        for key in list(self.recent):
            if key[0] == gid and (mid is None or key[1]==mid):
                del self.recent[key]

    def arm(self, gid):
        self.disarm(gid)
        self.start_live_window(gid)

    def start_live_window(self, gid):
        # Under the same lock as joins. The timestamp alone cannot distinguish
        # two events on one clock tick. Keep only the ambiguous pre-existing IDs.
        start = time.time()
        self.before_live[gid] = {row[0] for row in self.inbox.db.execute(
            "SELECT mid FROM arrivals WHERE gid=? AND joined>=?", (gid, start))}
        self.live[gid] = start
        self.live_session[gid] = object()

    def prune(self):
        self.inbox.prune()
        now = time.time()
        self.rules.prune(now)
        windows = {}
        for key, posts in list(self.recent.items()):
            gid = key[0]
            if gid not in windows:
                windows[gid] = self.rules.get(gid)[0]["repeat_seconds"]
            if posts[-1][0] < now - windows[gid]:
                del self.recent[key]

    async def joined(self,group,mid,when,now=None,member=None):
        gid=group["groupId"]
        if group.get("useRelays") or group.get("businessChat"):
            return
        now = time.time() if now is None else now
        surge = self.rules.joined(gid,mid,when,now,self.live.get(gid,0))
        if surge and self.raids:
            await self.raids.joined(gid)
        if self.waits:
            await self.waits.joined(gid, mid, when, now, member)

    async def ingest(self, entry, now=None):
        """Only incoming, main-thread group messages can reach the rules."""
        now = time.time() if now is None else now
        info, item = entry["chatInfo"], entry["chatItem"]
        if info["type"] != "group" or info.get("groupChatScope"):
            return
        group = info["groupInfo"]
        gid = group["groupId"]
        if group.get("useRelays") or group.get("businessChat"):
            return
        event = item.get("content", {}).get("rcvGroupEvent") or {}
        if event.get("type") in ("memberAdded", "memberAccepted"):
            joined = timestamp(item["meta"])
            if 0 < joined <= now + 2:
                await self.joined(group,event["groupMemberId"],joined,now)
            return
        content = received(item)
        if not content:
            return
        if content["type"] == "report":
            await self.report(group, item, content, now)
            return
        if content["type"] not in POSTS:
            return
        text = content.get("text", "").strip()
        meta = item["meta"]
        if meta.get("itemLive") or meta.get("itemEdited") or meta.get("forwardedByMember"):
            return
        member = item["chatDir"]["groupMember"]
        if member.get("memberRole") not in ORDINARY or member.get("groupId") != gid:
            return
        iid = meta["itemId"]
        sent = timestamp(meta)
        mid = member["groupMemberId"]
        # A post can arrive before the Observer change propagates. Do not run any
        # warnings, strike rules, escalation, or rate counters during the wait.
        if self.waits and self.waits.restricted(gid, member, sent):
            hit = Match("wait", "Sent during the posting wait.", "remove")
            decision = self.inbox.record_post(group, member, item, [iid], [hit], self.rules.get(gid)[0], now)
            if decision:
                await self.respond(gid, decision[0], member, "remove", sent, now, notify=decision[1])
                return decision[0]
            return
        skips = self.members.exemptions(gid,member) if self.members else set()
        hits, links = self.rules.check(gid, mid, item, sent, now, self.live.get(gid, 0), skips)
        config = self.rules.get(gid)[0]
        copies = []
        if not links.trusted and content["type"] in ("text", "link") and not item.get("quotedItem"):
            copies = self.check_spam(gid, mid, item, text, sent, now, skips, config, hits, links.present)
        if not hits:
            return

        # Rank once across all eligible rules. Only a winning repeat rule can target earlier copies.
        # On an exact tie, keep identical copies together in a single case.
        hits.sort(key=lambda h: (h.priority(config), h.kind in ("repeat", "flood")), reverse=True)
        hit = hits[0]
        batch = hit.kind in ("flood", "repeat")
        decision = self.inbox.record_post(group, member, item, copies if batch else [iid], hits, config, now)
        if not decision:
            return
        case_id, notify = decision
        # Keep the sliding window. record_post excludes already decided copies.
        await self.respond(gid, case_id, member, hit.action, sent, now, notify=notify,source=hit.source or hit.kind)
        return case_id

    def check_spam(self, gid, mid, item, text, sent, now, skips, config, hits, has_link):
        iid = item["meta"]["itemId"]
        armed = self.live.get(gid, 0)
        if "similar" not in skips and self.rules.similar(gid, mid, iid, text, sent, now, armed):
            hits.append(Match("similar", f"{config['similar_count']} similar messages from one member "
                              f"in {config['similar_seconds']}s.", config["similar_action"]))
        # Keep the existing repeated-post thresholds separate from link detection.
        linked = bool(URL.search(text))
        if (config["coordinated"] and "coordinated" not in skips and
                self.rules.coordinated(gid, mid, iid, text, sent, now, armed, linked or has_link)):
            hits.append(Match("coordinated", "3 members shared matching messages in 1 minute.", "review"))
        if not has_link and not linked and len(text) < 20:
            return []
        key = (gid, mid, fingerprint(signature(item)))
        copies = []
        count, seconds = config["repeat_count"], config["repeat_seconds"]
        # Only collect fresh arrivals for Live batches, even for a longer detection window.
        arrival_window = min(seconds, WINDOW) if gid in self.live else seconds
        if (linked or len(text) >= 20) and max(armed, now - arrival_window) <= sent <= now + 2:
            posts = self.recent.setdefault(key, deque(maxlen=count))
            while posts and posts[0][0] < now - seconds:
                posts.popleft()
            if any(post[1] == iid for post in posts):
                return []
            posts.append((sent, iid))
            repeated = config["flood"] if linked else config["repeat_action"]
            if (len(posts) == count and "flood" not in skips and repeated != "off"
                    and max(t for t, _ in posts) - min(t for t, _ in posts) <= seconds):
                copies = [i for _, i in posts]
                hits.append(Match("flood" if linked else "repeat",
                                  f"{count} identical messages from one member in {seconds}s.", repeated))
        lure = config["lure_action"]
        if (has_link and "lure" not in skips and lure != "off" and LURE.search(text)
                and (hits or lure in REMOVALS or len(self.recent.get(key, ())) <= 1)):
            hits.append(Match("link", "A link appears alongside language often used in scams.", lure))
        return copies

    async def respond(self, gid, case_id, member, action, sent, now, *, notify=True, source=None):
        if (action != "review" and gid in self.live
                and max(self.live[gid], now - WINDOW) <= sent <= now + 2):
            try:
                await self.apply_post(case_id, action, automatic=True, sender=member,source=source)
                return
            except ReviewError:
                notify = True
        if notify:
            await self.alert()

    async def report(self, group, item, content, now):
        # The outer sender is the reporter. Only the quoted original can be moderated.
        quote = item.get("quotedItem") or {}
        direction = quote.get("chatDir") or {}
        member = direction.get("groupMember") or {}
        quoted = quote.get("content") or {}
        text = quoted.get("text", "").strip()
        target = (direction.get("type") == "groupRcv" and member.get("groupId") == group["groupId"]
                  and member.get("groupMemberId") and quote.get("itemId"))
        original = None
        valid = target and text and quoted.get("type") in ("text", "link")
        if target and quoted.get("type") in ATTACHMENTS and self.api:
            # Quotes can omit attachment metadata. Bind the decision to the original.
            try:
                chat = await self.api.api_get_chat("group", group["groupId"], 200)
                info = chat["chatInfo"]
                if (info["type"] == "group" and not info.get("groupChatScope")
                        and info["groupInfo"]["groupId"] == group["groupId"]):
                    for post in chat["chatItems"]:
                        if post["meta"]["itemId"] != target:
                            continue
                        body = received(post)
                        author = post["chatDir"].get("groupMember") or {}
                        if (body and body["type"] == quoted["type"] and not post["meta"].get("itemEdited")
                                and not post["meta"].get("itemLive") and author.get("groupId") == group["groupId"]
                                and author.get("groupMemberId") == member["groupMemberId"]):
                            text = description(post)
                            original, valid = post, True
                        break
            except Exception:
                # Keep the report even if the original has disappeared.
                valid = False
        ids = [quote["itemId"]] if valid else []
        reason = "Reported for " + {"spam": "spam", "content": "inappropriate content",
                                     "community": "a rule violation", "profile": "a profile issue"}.get(
                                         content.get("reason"), "another reason") + "."
        if content.get("text"):
            reason += " " + content["text"][:350]
        error = "" if valid else "Couldn’t verify this post. Check the original in SimpleX."
        matches = self.inbox.matching(group["groupId"], ids)
        if matches:
            for row in matches:
                if row["status"] == "pending" or (row["status"] == "kept" and row["kind"] != "report"):
                    self.inbox.db.execute("UPDATE cases SET kind='report',report_id=?,planned=0,plan='',matches='[]',reason=?,changed=?,status='pending',revision=revision+1 WHERE id=?",
                                          (item["meta"]["itemId"], reason, now, row["id"]))
                    await self.alert()
            return
        case_id=self.inbox.add(group, member, text or "Original unavailable", ids, "report", reason, now, error, item=original)
        self.inbox.db.execute("UPDATE cases SET report_id=? WHERE id=?", (item["meta"]["itemId"],case_id))
        await self.alert()

    async def alert(self,text="Vena has new messages for review. Open your local inbox."):
        if self.recipient is None or time.monotonic() < self.next_alert:
            return
        self.next_alert = time.monotonic() + 60
        try:
            await self.api.api_send_text_message(["direct", self.recipient],text)
            self.alert_error = ""
        except Exception:
            self.alert_error = "SimpleX alert could not be sent. Your inbox is up to date."

    async def checked_group(self, gid, feature, count=1):
        chat = await self.api.api_get_chat("group", gid, count)
        info = chat["chatInfo"]
        group = info.get("groupInfo") or {}
        if (info["type"] != "group" or info.get("groupChatScope") or group.get("groupId") != gid
                or group.get("useRelays") or group.get("businessChat")):
            self.disarm(gid)
            raise ReviewError("Group unavailable. Live moderation is off.")
        details = group_details(group)
        if gid in self.groups:
            self.groups[gid] = details
        if not details["eligible"]:
            self.disarm(gid)
            if feature or details["status"] not in ACTIVE:
                raise ReviewError(role_issue(details["role"], "live") or "Group inactive. Live moderation is off.")
        if feature is None:
            return chat
        issue = role_issue(details["role"], feature)
        if issue:
            raise ReviewError(issue)
        return chat

    async def checked_author(self, gid, mid, feature, count=1, *, verify=None):
        chat = await self.checked_group(gid, feature, count)
        own = chat["chatInfo"]["groupInfo"]["membership"]
        members = await self.api.api_list_members(gid)
        author = next((m for m in members if m["groupMemberId"] == mid), None)
        if (not author or author["memberRole"] not in ORDINARY or author["groupId"] != gid
                or mid == own.get("groupMemberId") or author.get("memberStatus") in
                {"removed","left","deleted","invited","rejected","pending_approval","pending_review"}):
            raise ReviewError("This author is unavailable or protected. Check in SimpleX.")
        if verify:
            verify(chat["chatInfo"]["groupInfo"], members, author)
        return author, chat

    async def remove(self, case_id, automatic=False, expected_delete=None):
        await self.apply_post(case_id, "remove", automatic, expected_delete)

    async def apply_post(self, case_id, action, automatic=False, expected_delete=None, sender=None, source=None):
        row = self.inbox.get(case_id)
        gid = row["gid"]
        ids = json.loads(row["targets"])
        if gid not in self.live or self.api is None:
            raise ReviewError("Live moderation is off for this group.")
        if row["status"] != "pending" or not ids or not row["mid"]:
            raise ReviewError("There is no verified pending message to remove.")
        follow = {"warn": "warn", "remove_warn": "warn", "remove_strike": "strike", "remove_block": "ban"}.get(action)
        try:
            # Re-read originals and current permissions. Never trust IDs from the browser.
            author, chat = await self.checked_author(gid, row["mid"], "remove", 200)
            if follow and (not self.members or not author.get("memberId") or not sender or
                           sender.get("memberId") != author["memberId"] or author.get("memberStatus") not in ACTIVE):
                raise ReviewError("Member identity changed. Check this message.")
            if automatic and self.members and RULE_KEYS.get(row["kind"], row["kind"]) in self.members.exemptions(gid, author):
                raise ReviewError("This member is now exempt from this rule.")
            if expected_delete is not None and expected_delete != full_delete(chat["chatInfo"]["groupInfo"]):
                raise ReviewError("Deletion settings changed. Check the updated confirmation.")
            originals = {i["meta"]["itemId"]: i for i in chat["chatItems"]}
            # Prior copies can span the selected interval. The triggering post must
            # still pass the usual 30-second check and all copies must be from this Live session.
            copy_window = self.rules.get(gid)[0]["repeat_seconds"] if row["kind"] in ("repeat", "flood") else WINDOW
            for iid in ids:
                item = originals.get(iid)
                body = received(item) if item else None
                if (not body or body["type"] not in POSTS
                        or item["chatDir"]["groupMember"]["groupMemberId"] != row["mid"]
                        or (row["media"] and body["type"] != row["media"])
                        or (not row["media"] and body["type"] not in ("text", "link"))
                        or fingerprint(signature(item) if row["media"] else body.get("text", "").strip()) != row["digest"]
                        or item["meta"].get("itemLive") or item["meta"].get("itemEdited")):
                    raise ReviewError("Original changed or unavailable in recent history. Check in SimpleX.")
                waiting = automatic and row["kind"] == "wait"
                if waiting and (not self.waits or not self.waits.restricted(gid, author, timestamp(item["meta"]))):
                    raise ReviewError("Posting access changed. Check this message.")
                if (follow or waiting) and item["chatDir"]["groupMember"].get("memberId") != author["memberId"]:
                    raise ReviewError("Original author changed. Check this message.")
                max_age = WINDOW if iid == ids[-1] else max(WINDOW, copy_window)
                if automatic and ((not row["planned"] and action != "warn") or row["kind"] == "report"
                                  or timestamp(item["meta"]) < max(self.live[gid], time.time() - max_age)):
                    raise ReviewError("This message needs a manual check.")
            if action == "warn":
                if automatic and counts_for_escalation(self.rules.get(gid)[0], source, action):
                    await self.members.escalate(gid, author, case_id, source, warning_kind=row["kind"])
                else:
                    await self.members.post_action(gid, author, "warn", row["kind"], case_id=case_id)
                self.inbox.finish_post(row, "handled")
                return
            results = await self.api.api_delete_member_chat_item(gid, ids)
            confirmed = {result["deletedChatItem"]["chatItem"]["meta"]["itemId"] for result in results
                         if result["deletedChatItem"]["chatInfo"]["groupInfo"]["groupId"] == gid}
            if confirmed != set(ids):
                raise ReviewError("Removal was only partly confirmed. Check SimpleX before acting again.")
        except Exception as exc:
            message = str(exc) if isinstance(exc, ReviewError) else "Action unconfirmed. Check the group in SimpleX."
            self.inbox.update(case_id, "pending", message)
            raise ReviewError(message) from exc
        if automatic:
            self.inbox.finish_post(row, "automatic")
        else:
            self.inbox.update(case_id, "removed")
        # Confirm removal first. One explicit consequence replaces ordinary escalation.
        if follow:
            try:
                await self.members.post_action(gid, author, follow, row["kind"], case_id=case_id)
            except Exception:
                detail = {"warn": "warning", "strike": "strike", "ban": "posting block"}[follow]
                self.members.log(gid, row["mid"], row["author"], row["room"], "failed",
                                 f"Message removed. Check the {detail} before retrying.")
                await self.alert()
        elif automatic and self.members and counts_for_escalation(self.rules.get(gid)[0], source, action):
            await self.members.escalate(gid,author,case_id,source)
