# SPDX-License-Identifier: AGPL-3.0-only
"""Temporary Observer roles for confirmed new members. All mutations run under Vena's lock."""
import logging
import time

from members import identity
from moderation import ACTIVE, group_name, label
from rules import ReviewError, wait_duration

# A confirmed approval can precede the direct connection. Never use a connection
# notification alone as proof that an existing member just joined.
JOINED = ACTIVE | {"accepted", "introduced", "intro-inv"}


class PostingWait:
    def __init__(self, rook):
        self.mod = rook.mod
        self.members = rook.members
        self.db = self.mod.inbox.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS posting_waits (
                gid INTEGER, mid INTEGER, identity TEXT NOT NULL, joined REAL NOT NULL,
                deadline REAL NOT NULL, status TEXT NOT NULL, stamp TEXT, retry REAL DEFAULT 0,
                PRIMARY KEY(gid,mid)
            );
            CREATE INDEX IF NOT EXISTS posting_due ON posting_waits(status,deadline);
        """)
        if "normal_deadline" not in {r[1] for r in self.db.execute("PRAGMA table_info(posting_waits)")}:
            self.db.execute("ALTER TABLE posting_waits ADD COLUMN normal_deadline REAL")

    def extend(self, gid, arrivals, minutes, now):
        # Only extend our own still-running timers. Early releases remain final.
        for mid in arrivals:
            row = self.find(gid, mid)
            if not row or row["status"] not in ("observer","filter") or row["deadline"] <= now:
                continue
            if "raid" in self.members.options(gid, mid, row["identity"])["skips"]:
                continue
            deadline = row["joined"] + minutes * 60
            if deadline > row["deadline"]:
                self.db.execute("UPDATE posting_waits SET normal_deadline=deadline,deadline=? WHERE gid=? AND mid=?",
                                (deadline,gid,mid))

    def restore(self, gid):
        self.db.execute("""UPDATE posting_waits SET deadline=normal_deadline,normal_deadline=NULL
                           WHERE gid=? AND normal_deadline IS NOT NULL""", (gid,))

    def find(self, gid, mid):
        return self.db.execute("SELECT * FROM posting_waits WHERE gid=? AND mid=?", (gid, mid)).fetchone()

    def state(self):
        return [dict(row) for row in self.db.execute(
            "SELECT gid,mid,identity,deadline,status FROM posting_waits WHERE status!='done'")]

    def finish(self, gid, mid):
        # A duplicate join event after an early release must not restart the timer.
        self.db.execute("UPDATE posting_waits SET status='done' WHERE gid=? AND mid=?", (gid, mid))

    def role_event(self, group, mid, actor):
        if mid is not None and (actor is None or actor != group["membership"].get("groupMemberId")):
            self.finish(group["groupId"], mid)

    def restricted(self, gid, member, sent):
        if gid not in self.mod.live or not member.get("memberId"):
            return False
        row = self.find(gid, member["groupMemberId"])
        return bool(row and row["status"] in ("pending", "observer", "filter")
                    and identity(member) == row["identity"] and row["joined"]-2 <= sent < row["deadline"])

    def connected(self, member):
        # Completing the initial connection can change updatedAt. Only accept the
        # stamp on a known, unchanged Observer from this uninterrupted Live session.
        gid, mid = member["groupId"], member["groupMemberId"]
        if gid not in self.mod.live or member.get("memberRole") != "observer" or not member.get("updatedAt"):
            return
        self.db.execute("""UPDATE posting_waits SET stamp=? WHERE gid=? AND mid=? AND identity=?
                           AND status='observer' AND joined>=? AND deadline>? AND stamp<?""",
                        (member["updatedAt"], gid, mid, identity(member), self.mod.live[gid],
                         time.time(), member["updatedAt"]))

    async def current(self, gid, mid):
        if gid not in self.mod.live:
            raise ReviewError("Enable Live before changing posting access.")
        chat = await self.mod.checked_group(gid, "role")
        group = chat["chatInfo"]["groupInfo"]
        roster = await self.mod.api.api_list_members(gid)
        member = next((m for m in roster if m["groupMemberId"] == mid and m["groupId"] == gid
                       and m.get("memberId")
                       and mid != group["membership"].get("groupMemberId")), None)
        return group, member

    async def changed(self, gid, mid, key, role):
        await self.mod.api.api_set_members_role(gid, [mid], role)
        roster = await self.mod.api.api_list_members(gid)
        return next((m for m in roster if m["groupMemberId"] == mid and m["groupId"] == gid
                     and m.get("memberId") and identity(m) == key and m["memberRole"] == role
                     and m["memberStatus"] in JOINED), None)

    def log(self, group, member, action, detail):
        self.members.log(group["groupId"], member["groupMemberId"], label(member),
                         group_name(group), action, detail)

    async def joined(self, gid, mid, joined, now, event_member=None):
        normal = self.mod.rules.get(gid)[0]["wait_minutes"]
        raid = self.mod.raids.get(gid)
        minutes = max(normal, raid["minutes"]) if raid and raid["until"] > now else normal
        if (not minutes or gid not in self.mod.live or not max(self.mod.live[gid], now-30) <= joined <= now+2
                or self.find(gid, mid)):
            return
        first = self.db.execute("SELECT joined FROM arrivals WHERE gid=? AND mid=?", (gid, mid)).fetchone()
        if first and (first[0] < self.mod.live[gid] or mid in self.mod.before_live.get(gid, ())):
            return
        if first:
            joined = min(joined, first[0])
        member = event_member
        try:
            group, member = await self.current(gid, mid)
            if not member or member["memberStatus"] not in JOINED or (event_member and (not event_member.get("memberId")
                              or identity(member) != identity(event_member))):
                return
            key = identity(member)
            skips = self.members.exemptions(gid, member)
            if "raid" in skips:
                minutes = normal
            eligible = (minutes and member["memberRole"] == "member" and not member.get("blockedByAdmin")
                        and (not event_member or event_member.get("memberRole") == "member")
                        and "new" not in skips)
            self.db.execute("""INSERT INTO posting_waits(gid,mid,identity,joined,deadline,status,normal_deadline)
                               VALUES(?,?,?,?,?,?,?)""",
                            (gid, mid, key, joined, joined + minutes * 60, "pending" if eligible else "done",
                             joined + normal * 60 if minutes > normal else None))
            if not eligible:
                return
            # Only a successful command AND a matching reread give Vena permission to restore.
            after = await self.changed(gid, mid, key, "observer")
            if not after:
                raise ReviewError("Observer role unconfirmed.")
            self.db.execute("UPDATE posting_waits SET status='observer',stamp=? WHERE gid=? AND mid=?",
                            (after.get("updatedAt"), gid, mid))
            self.log(group, member, "waiting", "Read-only for " + wait_duration(minutes) + ".")
        except Exception as exc:
            logging.warning("Posting wait not confirmed (%s)", type(exc).__name__)
            self.db.execute("UPDATE posting_waits SET status='filter' WHERE gid=? AND mid=? AND status='pending'",
                            (gid, mid))
            self.members.log(gid, mid, label(member or {}),
                             self.mod.groups.get(gid, {}).get("name", "Group"), "failed",
                             "Posting wait unconfirmed. Check the member’s role in SimpleX.")
            await self.mod.alert()

    async def release(self, row, manual=False):
        gid, mid, key = row["gid"], row["mid"], row["identity"]
        group, member = await self.current(gid, mid)
        if not member:
            raise ReviewError("Member unavailable. Refresh Members.")
        if (identity(member) != key or member["memberRole"] != "observer"
                or member["memberStatus"] in {"removed", "deleted", "left", "rejected"}):
            self.finish(gid, mid)
            if manual:
                raise ReviewError("Membership changed. Refresh Members.")
            return
        if member["memberStatus"] not in JOINED or member.get("blockedByAdmin"):
            raise ReviewError("This member is blocked. Check their posting ban first.")
        if row["status"] != "observer" or member.get("updatedAt") != row["stamp"]:
            self.db.execute("UPDATE posting_waits SET status='check' WHERE gid=? AND mid=?", (gid, mid))
            self.log(group, member, "failed", "Observer role changed or unconfirmed. Check the role in SimpleX.")
            await self.mod.alert()
            if manual:
                raise ReviewError("Role changed. Check the member’s role before changing posting access.")
            return
        if not await self.changed(gid, mid, key, "member"):
            raise ReviewError("Role change unconfirmed. Refresh Members.")
        self.finish(gid, mid)
        self.log(group, member, "posting", "Allowed early." if manual else "Waiting period ended.")

    async def allow(self, gid, data):
        mid = data.get("mid")
        row = self.find(gid, mid) if type(mid) is int else None
        if (not row or row["status"] not in ("observer", "filter") or data.get("confirm") is not True
                or row["identity"] != data.get("identity") or data.get("deadline") != row["deadline"]):
            raise ReviewError("Waiting period changed. Refresh Members.")
        if row["status"] == "filter":
            group, member = await self.current(gid, mid)
            if (member and identity(member) == row["identity"] and member["memberRole"] == "member"
                    and member["memberStatus"] in JOINED and not member.get("blockedByAdmin")):
                self.finish(gid, mid)
                self.log(group, member, "posting", "Allowed early.")
                return
        await self.release(row, manual=True)

    async def tick(self):
        now = time.time()
        rows = self.db.execute("""SELECT * FROM posting_waits WHERE status IN ('observer','filter','pending')
                                  AND deadline<=? AND retry<=? ORDER BY deadline""", (now, now)).fetchall()
        for row in rows:
            gid, mid = row["gid"], row["mid"]
            if gid not in self.mod.live:
                continue
            try:
                await self.release(row)
            except Exception as exc:
                logging.warning("Posting access restore delayed (%s)", type(exc).__name__)
                self.db.execute("UPDATE posting_waits SET retry=? WHERE gid=? AND mid=?", (now+30, gid, mid))
                if not row["retry"]:
                    self.members.log(gid, mid, "Member #" + str(mid), self.mod.groups.get(gid, {}).get("name", "Group"),
                                     "failed", "Posting access delayed. Vena will retry.")
                    await self.mod.alert()

    def prune(self, now):
        self.db.execute("DELETE FROM posting_waits WHERE status IN ('done','check') AND deadline<?", (now-86400*30,))
