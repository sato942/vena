# SPDX-License-Identifier: AGPL-3.0-only
"""One temporary protection session per group, serialized by Vena's action lock."""
import logging
import time

from group_control import edit_profile
from members import identity
from moderation import group_name
from rules import ReviewError, protection_role, wait_duration


def reviewing(info):
    return (info["groupProfile"].get("memberAdmission") or {}).get("review") == "all"


class RaidProtection:
    def __init__(self, rook):
        self.rook = rook
        self.mod = rook.mod
        self.db = self.mod.inbox.db
        self.notices = {}
        self.db.execute("""CREATE TABLE IF NOT EXISTS raid_sessions (
            gid INTEGER PRIMARY KEY, own TEXT NOT NULL, started REAL NOT NULL, until REAL NOT NULL,
            admission TEXT NOT NULL, minutes INTEGER NOT NULL, alerts INTEGER NOT NULL, retry REAL DEFAULT 0)""")

    def get(self, gid):
        return self.db.execute("SELECT * FROM raid_sessions WHERE gid=?", (gid,)).fetchone()

    def state(self, gid):
        row = self.get(gid)
        if row:
            return {k:row[k] for k in ("started","until","admission","minutes","retry")}

    def override(self, gid):
        # Another owner or a manual edit in Vena now controls this setting.
        self.db.execute("UPDATE raid_sessions SET admission='manual' WHERE gid=?", (gid,))

    def group_updated(self, event):
        before, after = event.get("fromGroup"), event.get("toGroup")
        actor = (event.get("member_") or {}).get("groupMemberId")
        if (before and after and before["groupId"] == after["groupId"] and reviewing(before) != reviewing(after)
                and (not reviewing(after) or actor is not None and actor != after["membership"].get("groupMemberId"))):
            self.override(after["groupId"])

    def record(self, gid, action, detail):
        name = self.mod.groups.get(gid, {}).get("name", "Group")
        self.rook.members.log(gid, 0, "Vena", name, action, detail)

    async def notify(self, gid, text):
        if self.mod.recipient is None or self.rook.demo:
            return
        # Respect the shared private-alert cooldown. Never deliver a queued
        # notice to a different contact or report a start after the raid ended.
        self.notices[gid] = (self.mod.recipient, text)
        await self.flush()

    async def flush(self):
        for gid, (recipient, text) in list(self.notices.items()):
            if recipient != self.mod.recipient:
                del self.notices[gid]
            elif time.monotonic() >= self.mod.next_alert:
                del self.notices[gid]
                await self.mod.alert(text)

    async def change(self, info, enabled):
        gid = info["groupId"]
        profile = edit_profile(info, "admission", {"review":enabled})
        if self.rook.demo:
            info["groupProfile"] = profile
            return
        updated = await self.mod.api.api_update_group_profile(gid, profile)
        if (updated["groupId"] != gid or identity(updated["membership"]) != identity(info["membership"])
                or reviewing(updated) != enabled):
            raise ReviewError("Check link approval in SimpleX.")

    async def start(self, gid, manual=False):
        if not self.rook.demo and gid not in self.mod.live:
            raise ReviewError("Enable Live to activate protection.")
        if self.get(gid):
            raise ReviewError("Protection is already active.")
        config = self.mod.rules.get(gid)[0]
        if not manual and not config["raid"]:
            return
        info = await self.rook.control.info(gid, protection_role(config))
        now = time.time()
        until = now + config["raid_minutes"] * 60
        admission = "off"
        if config["raid_approval"]:
            admission = "existing" if reviewing(info) else "unconfirmed"
        self.db.execute("INSERT INTO raid_sessions VALUES(?,?,?,?,?,?,?,0)",
                        (gid,identity(info["membership"]),now,until,admission,
                         config["raid_wait"],config["raid_alerts"]))
        if not manual and config["raid_wait"]:
            self.rook.waits.extend(gid, self.mod.rules.joins[gid], config["raid_wait"], now)
        self.mod.rules.joins.pop(gid, None)
        if admission == "unconfirmed":
            try:
                await self.change(info, True)
                self.db.execute("UPDATE raid_sessions SET admission='temporary' WHERE gid=?", (gid,))
                admission = "temporary"
            except Exception as exc:
                logging.warning("Link approval not confirmed (%s)", type(exc).__name__)
        detail = ("Activated manually" if manual else "Join surge detected") + " · " + wait_duration(config["raid_minutes"])
        if admission == "unconfirmed":
            detail += ". Check link approval in SimpleX."
        self.record(gid, "raid", detail)
        if config["raid_alerts"]:
            await self.notify(gid, "Vena Guard · Raid protection started in " + group_name(info) + ". " + detail)

    async def joined(self, gid):
        if gid not in self.mod.live or self.get(gid):
            return
        try:
            await self.start(gid)
        except Exception as exc:
            logging.warning("Raid protection unavailable (%s)", type(exc).__name__)
            self.mod.rules.joins.pop(gid,None)
            self.record(gid,"failed","Could not activate raid protection. Check Vena’s role and connection.")
            if self.mod.rules.get(gid)[0]["raid_alerts"]:
                await self.notify(gid, "Vena could not start raid protection. Check the group in Vena.")

    async def end(self, gid):
        row = self.get(gid)
        if not row or (not self.rook.demo and gid not in self.mod.live):
            raise ReviewError("Check the group’s Live status and refresh.")
        # Release only the extra wait. The normal wait still runs from the original join.
        self.rook.waits.restore(gid)
        if row["admission"] == "temporary":
            try:
                info = await self.rook.control.info(gid, "admission")
                if identity(info["membership"]) != row["own"]:
                    raise ReviewError("Membership changed.")
                if reviewing(info):
                    await self.change(info, False)
            except Exception as exc:
                logging.warning("Link approval restoration delayed (%s)",type(exc).__name__)
                now = time.time()
                self.db.execute("UPDATE raid_sessions SET retry=?,until=min(until,?) WHERE gid=?", (now+30,now,gid))
                if not row["retry"]:
                    self.record(gid, "failed", "Could not restore link approval. Vena will retry.")
                    if row["alerts"]:
                        await self.notify(gid,"Vena could not restore link approval. Check the group in Vena.")
                raise ReviewError("Check link approval. Vena will retry while Live.") from exc
        self.db.execute("DELETE FROM raid_sessions WHERE gid=?", (gid,))
        self.mod.rules.joins.pop(gid,None)
        detail = "Check link approval in SimpleX." if row["admission"] == "unconfirmed" else "Normal posting rules apply."
        self.record(gid,"raidEnd",detail)
        if row["alerts"]:
            name = self.mod.groups[gid]["name"]
            await self.notify(gid, "Vena Guard · Raid protection ended in " + name + ". " + detail)

    async def action(self, gid, data):
        if (gid not in self.mod.groups or data.get("confirm") is not True
                or self.mod.rules.get(gid)[1] != data.get("revision")):
            raise ReviewError("Check the current settings and confirm.")
        if data["op"] == "raidStart":
            if data.get("started") is not None:
                raise ReviewError("Refresh the group.")
            await self.start(gid, manual=True)
        else:
            row = self.get(gid)
            if not row or row["started"] != data.get("started"):
                raise ReviewError("Protection changed. Refresh the group.")
            await self.end(gid)
            await self.rook.waits.tick()

    async def tick(self):
        now = time.time()
        for row in self.db.execute("SELECT gid FROM raid_sessions WHERE until<=? AND retry<=?",(now,now)).fetchall():
            gid = row["gid"]
            if gid in self.mod.live or self.rook.demo:
                try:
                    await self.end(gid)
                except ReviewError:
                    pass
        await self.flush()
