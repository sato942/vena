# SPDX-License-Identifier: AGPL-3.0-only
"""Group-local name checks. Only verified, fresh matches can trigger live actions."""
import json
import time

from disguises import Disguises
from members import identity, mention
from moderation import ACTIVE, ORDINARY, ROLE_LEVEL, fingerprint, timestamp
from rules import NAME_ACTIONS, ReviewError, block_length, plan

KINDS = {"reserved", "lookalike"}
STALE = "This name or membership changed. Refresh the inbox."
WARNING = "Please choose a different display name. This name is reserved in this group."


def display(member):
    # localDisplayName may be an alias or have a suffix added by SimpleX.
    return (member.get("memberProfile") or {}).get("displayName", "")


def match_key(match):
    # Hash only the original identity and spelling fields. Changing an action
    # or explanation must not reopen an old case or penalize the member.
    return fingerprint(json.dumps(match[:4]))


class ProtectedNames:
    def __init__(self, config, info, members):
        self.exact = dict.fromkeys(config["reserved_names"])
        self.staff = set()
        self.mode = config["name_disguises"]
        self.action = config["name_action"]
        for m in [info["membership"], *members]:
            if (m.get("groupId") != info["groupId"] or m.get("memberStatus") not in ACTIVE
                    or m.get("memberRole") not in ROLE_LEVEL):
                continue
            if m.get("memberId"):
                self.staff.add(m["memberId"])
            if config["protect_staff"] and display(m):
                self.exact[display(m)] = None
        self.disguises = Disguises(self.exact) if self.mode != "off" else None

    def match(self, name):
        if name in self.exact:
            if self.action == "off":
                return None
            return "reserved", name, "Exact display name", self.action
        if self.disguises and (hit := self.disguises.find(name, name=True)):
            action = self.mode if hit.clear else "review"
            return "lookalike", hit.target, hit.detail, action

    def warning(self, name):
        hit = self.match(name)
        if hit:
            return ("Reserved name" if hit[0] == "reserved" else "Looks like") + f" “{hit[1]}”"
        return ""


class NameProtection:
    def __init__(self, rook):
        self.rook = rook
        self.mod = rook.mod
        self.db = self.mod.inbox.db
        self.errors = {}
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS name_checks (
                gid INTEGER, mid INTEGER, identity TEXT, match_key TEXT,
                case_id INTEGER UNIQUE, PRIMARY KEY (gid,mid)
            );
            CREATE TABLE IF NOT EXISTS name_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, gid INTEGER, mid INTEGER, identity TEXT,
                name TEXT, UNIQUE(gid,mid,identity,name)
            );
        """)

    def config(self, gid):
        return self.mod.rules.get(gid)[0]

    def cases(self, *, activity=False):
        rows = self.mod.inbox.list(activity=activity)
        if any(r["kind"] in KINDS and r["status"] == "pending" for r in rows):
            keys = dict(self.db.execute("SELECT case_id,identity FROM name_checks"))
            for row in rows:
                if row["kind"] in KINDS and row["status"] == "pending":
                    row["memberKey"] = keys.get(row["id"])
                    timer = self.mod.rename_waits.get((row["gid"], row["mid"]))
                    if timer and timer[0] == row["id"]:
                        row["renameDue"] = timer[1]
        return rows

    def exceptions(self, gid):
        return [dict(r) for r in self.db.execute(
            "SELECT id,mid,name FROM name_permissions WHERE gid=? ORDER BY name", (gid,))]

    def current(self, gid):
        return (self.rook.demo and gid in self.mod.groups) or (self.rook.mode == "preview" and
                self.mod.groups.get(gid, {}).get("status") in ACTIVE and self.mod.api is not None)

    async def roster(self, gid):
        if not self.current(gid):
            raise ReviewError("Connect to this group first.")
        info = await self.rook.control.info(gid)
        members = await self.rook.desk.members(info)
        return info, members, ProtectedNames(self.config(gid), info, members)

    async def test(self, gid, text):
        if not isinstance(text, str) or not text.strip() or len(text) > 253:
            raise ReviewError("Enter a display name up to 253 characters.")
        _, _, names = await self.roster(gid)
        hit = names.match(text.strip())
        if not hit:
            return dict(action="Allow", reason="No protected name matched.")
        kind, protected, detail, action = hit
        reason = f"Exact match for “{protected}”." if kind == "reserved" else f"Resembles “{protected}”. {detail}."
        action_label = NAME_ACTIONS[action] + (" in Live" if action != "review" else "")
        details = plan(self.config(gid), action, names=True).partition(" · ")[2]
        return dict(action=action_label, reason=reason + (" " + details.capitalize() + "." if details else ""))

    def identify(self, info, names, member):
        gid, mid = info["groupId"], member.get("groupMemberId")
        own = info["membership"]
        if (member.get("groupId") != gid or not member.get("memberId") or type(mid) is not int
                or member["memberId"] == own.get("memberId") or mid == own.get("groupMemberId")
                or member.get("memberCategory") == "user" or member["memberId"] in names.staff
                or member.get("memberRole") not in ORDINARY or member.get("memberStatus") not in ACTIVE
                or not display(member)):
            return None
        name = display(member)
        hit = names.match(name)
        if not hit:
            return None
        key = identity(member)
        if self.db.execute("SELECT 1 FROM name_permissions WHERE gid=? AND mid=? AND identity=? AND name=?",
                           (gid, mid, key, name)).fetchone():
            return None
        return key, name, *hit

    def close(self, old):
        self.mod.cancel_rename(old["gid"], old["mid"])
        self.db.execute("""UPDATE cases SET status='cleared',error='',changed=?,revision=revision+1
                           WHERE id=? AND status IN ('pending','kept')""", (time.time(), old["case_id"]))
        self.db.execute("DELETE FROM name_checks WHERE case_id=?", (old["case_id"],))

    async def scan(self, gid, *, target=None, event_key=None, event_name=None, fresh=False):
        """Baseline and recovery scans are review-only. Repeated SDK events share one decision."""
        if not self.current(gid):
            return
        try:
            await self._scan(gid, target, event_key, event_name, fresh)
            if target is None:
                self.errors.pop(gid, None)
        except Exception:
            self.errors[gid] = "Couldn’t check names. Refresh the group to retry."

    async def _scan(self, gid, target, event_key, event_name, fresh):
        config = self.config(gid)
        old = {r["mid"]: r for r in self.db.execute("SELECT * FROM name_checks WHERE gid=?", (gid,))}
        if not (config["protect_staff"] or config["reserved_names"] or self.has_blocks(gid)):
            for row in old.values():
                self.close(row)
            return
        info, members, names = await self.roster(gid)
        if gid in self.mod.live:
            await self.release_renamed(gid, info, members, names, target)
        for m in members:
            mid = m["groupMemberId"]
            if target is not None and target != mid:
                continue
            prev = old.pop(mid, None)
            match = self.identify(info, names, m)
            if prev:
                if match and match_key(match) == prev["match_key"]:
                    continue
                self.close(prev)
            if not match:
                continue
            key, name, kind, protected, detail, action = match
            body = (f'Uses the reserved name “{protected}”.' if kind == "reserved"
                    else f'Resembles the protected name “{protected}”.')
            reason = detail + ("." if action != "review" else ". Review only.")
            case = self.mod.inbox.add(info, dict(m, localDisplayName=name), body, [], kind, reason, time.time(),
                                      plan=plan(config, action, names=True))
            self.db.execute("INSERT INTO name_checks VALUES (?,?,?,?,?)", (gid, mid, key, match_key(match), case))
            auto = (fresh and target == mid and gid in self.mod.live and action != "review"
                    and not self.rook.demo and (event_key is None or event_key == key)
                    and event_name == name and m.get("blockedByAdmin") is False)
            if auto:
                try:
                    await self.enforce(self.mod.inbox.get(case), action, automatic=True)
                    continue
                except Exception:
                    self.mod.inbox.update(case, "pending", "Action unconfirmed. Check the member in SimpleX.")
            if target == mid:
                await self.mod.alert("Vena flagged a member name. Open your local Inbox to review it.")
        for mid, row in old.items():
            if target is None or mid == target:
                self.close(row)

    async def refresh(self):
        for gid in list(self.mod.groups):
            await self.scan(gid)

    async def tick(self):
        """A warning can escalate only in the same uninterrupted Live session."""
        now = time.time()
        for (gid, mid), (case_id, deadline) in list(self.mod.rename_waits.items()):
            if gid not in self.mod.live or not self.current(gid):
                self.mod.cancel_rename(gid, mid)
                continue
            if now < deadline or self.mod.rename_waits.pop((gid, mid), None) is None:
                continue
            try:
                row = self.mod.inbox.get(case_id)
                if row["status"] == "pending":
                    # Re-read the actual name, role, membership and action immediately before blocking.
                    await self.enforce(row, "warn_ban", automatic=True, due=True)
            except Exception:
                await self.scan(gid, target=mid)
                self.db.execute("""UPDATE cases SET error=?,revision=revision+1 WHERE id=? AND status='pending'""",
                                ("Couldn’t confirm the block. Check this member in SimpleX.", case_id))

    def has_blocks(self, gid):
        return self.db.execute("SELECT 1 FROM moderation_members WHERE gid=? AND name_block IS NOT NULL LIMIT 1",
                               (gid,)).fetchone() is not None

    async def release_renamed(self, gid, info, members, names, target):
        blocks = self.db.execute("""SELECT * FROM moderation_members WHERE gid=? AND name_block IS NOT NULL""",
                                 (gid,)).fetchall()
        if not blocks:
            return
        current = {m["groupMemberId"]: m for m in members}
        for row in blocks:
            mid = row["mid"]
            if target is not None and mid != target:
                continue

            def acceptable(group, protected, person):
                return (person and person.get("memberId") and identity(person) == row["identity"]
                        and person.get("memberRole") in ORDINARY and person.get("memberStatus") in ACTIVE
                        and display(person) and fingerprint(display(person)) != row["name_block"]
                        and not self.identify(group, protected, person))

            if not acceptable(info, names, current.get(mid)):
                continue

            def verify(group, roster, person):
                if not acceptable(group, ProtectedNames(self.config(gid), group, roster), person):
                    raise ReviewError(STALE)

            await self.rook.members.act(gid, dict(row, action="lift", confirm=True), verify=verify)

    async def event(self, item_entry):
        info, item = item_entry["chatInfo"], item_entry["chatItem"]
        if info["type"] != "group" or info.get("groupChatScope"):
            return
        group = info["groupInfo"]
        if group.get("useRelays") or group.get("businessChat"):
            return
        change = item.get("content", {}).get("rcvGroupEvent") or {}
        kind, gid = change.get("type"), group["groupId"]
        event_name = event_key = None
        if kind == "memberProfileUpdated":
            before = change.get("fromProfile") or {}
            event_name = (change.get("toProfile") or {}).get("displayName")
            if not event_name or before.get("displayName") == event_name:
                return
            direction = item.get("chatDir", {})
            m = direction.get("groupMember") or {}
            if direction.get("type") != "groupRcv" or m.get("groupId") != gid or not m.get("memberId"):
                return
            if m.get("memberRole") in ROLE_LEVEL:
                await self.scan(gid)
                return
            mid, event_key = m.get("groupMemberId"), identity(m)
        elif kind in ("memberAdded", "memberAccepted"):
            mid = change.get("groupMemberId")
            event_name = (change.get("profile") or {}).get("displayName")
        elif kind in ("memberRole", "memberLeft", "memberDeleted"):
            await self.scan(gid)
            return
        else:
            return
        if type(mid) is int:
            now = time.time()
            sent = timestamp(item.get("meta", {}))
            fresh = max(self.mod.live.get(gid, 0), now - 30) <= sent <= now + 2
            await self.scan(gid, target=mid, event_key=event_key, event_name=event_name, fresh=fresh)

    async def joined(self, gid, member):
        if member.get("memberRole") in ROLE_LEVEL:
            await self.scan(gid)
        elif member.get("memberId"):
            await self.scan(gid, target=member["groupMemberId"], event_key=identity(member),
                            event_name=display(member) or None, fresh=True)

    async def renamed(self, group, before, after):
        gid = group["groupId"]
        if (group.get("useRelays") or group.get("businessChat") or display(before) == display(after)
                or not display(after) or not after.get("memberId") or after.get("groupId") != gid
                or any(before.get(k) != after.get(k) for k in ("groupId", "groupMemberId", "memberId"))):
            return
        await self.joined(gid, after)

    async def decide(self, case_id, req):
        row = self.mod.inbox.get(case_id)
        if (row["kind"] not in KINDS or row["status"] != "pending" or row["revision"] != req.get("version")
                or req.get("confirm") is not True or req.get("action") not in ("allow", "warn", "ban", "kick")):
            raise ReviewError(STALE)
        await self.enforce(row, req["action"])

    async def enforce(self, row, action, automatic=False, *, due=False):
        gid, mid = row["gid"], row["mid"]
        record = self.db.execute("SELECT * FROM name_checks WHERE case_id=?", (row["id"],)).fetchone()
        if not record or not self.current(gid):
            raise ReviewError(STALE)
        if action != "allow" and not self.rook.demo and gid not in self.mod.live:
            raise ReviewError("Preview only. No member actions.")

        config = self.config(gid)
        step = ("ban" if due else "warn") if action == "warn_ban" else action

        def verify(info, members, member):
            names = ProtectedNames(self.config(gid), info, members)
            match = self.identify(info, names, member)
            if not match or match_key(match) != record["match_key"]:
                raise ReviewError(STALE)
            # Recompute confidence and the configured action against the latest roster.
            if automatic and action != match[-1]:
                raise ReviewError(STALE)
            if action != "allow" and member.get("blockedByAdmin") is not False:
                raise ReviewError("Check this member’s existing posting block.")

        author = None
        if action == "allow" or self.rook.demo:
            info, members, _ = await self.roster(gid)
            author = next((m for m in members if m["groupMemberId"] == mid), None)
            if not author:
                raise ReviewError(STALE)
            verify(info, members, author)
        elif step != "ban":
            author, _ = await self.mod.checked_author(gid, mid, step, verify=verify)
        if action == "allow":
            self.db.execute("INSERT INTO name_permissions (gid,mid,identity,name) VALUES (?,?,?,?)",
                            (gid, mid, record["identity"], display(author)))
            self.close(record)
            self.mod.inbox.update(row["id"], "allowed")
            return
        if action == "kick":
            if self.rook.demo:
                next(m for m in self.rook.members.demo_rosters[gid] if m["id"] == mid)["status"] = "removed"
            else:
                results = await self.mod.api.api_remove_members(gid, [mid], False)
                if not any(m["groupId"] == gid and m["groupMemberId"] == mid and
                           identity(m) == record["identity"] for m in results):
                    raise ReviewError("Removal unconfirmed. Check SimpleX.")
            self.rook.members.log(gid, mid, row["author"], row["room"], "kick", "Name protection")
        else:
            member = self.rook.members.find(gid, mid)
            duration = config["name_block_for"] if automatic and step == "ban" else 0
            warning = WARNING
            if action == "warn_ban":
                minutes = config["name_grace"] // 60
                when = block_length(config["name_block_for"])
                warning = (f"Please change your display name within {minutes} minutes. "
                           f"This name is reserved. Otherwise, posting will be blocked {when}.")
            applied = await self.rook.members.act(gid, dict(action=step, mid=mid, identity=record["identity"],
                                        revision=member["revision"] if member else 0, confirm=True,
                                        mention=mention(author) if step == "warn" else None,
                                        duration=max(0, duration), reason=warning), verify=verify,
                                        case_id=row["id"] if automatic and step=="warn" else None,
                                        rename_from=fingerprint(row["author"]) if duration == -1 else None)
            if applied is False:
                # A rename deadline is only fair if the member got the required warning.
                self.mod.inbox.update(row["id"], "pending", "Warning paused. Review this name manually.")
                await self.mod.alert()
                return
            if action == "warn_ban" and not due:
                self.mod.rename_waits[gid, mid] = (row["id"], time.time() + config["name_grace"])
                self.db.execute("""UPDATE cases SET plan='',reason=?,revision=revision+1 WHERE id=?""",
                                ("Warning sent. Check the current name before taking further action.", row["id"]))
                return
        self.mod.cancel_rename(gid, mid)
        # The normal member log already records the action in Activity.
        self.mod.inbox.update(row["id"], "handled")

    async def revoke(self, gid, req):
        if req.get("confirm") is not True or type(req.get("permission")) is not int:
            raise ReviewError("Confirm the exception first.")
        if not self.db.execute("DELETE FROM name_permissions WHERE gid=? AND id=?",
                               (gid, req["permission"])).rowcount:
            raise ReviewError(STALE)
        await self.scan(gid)
