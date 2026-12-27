# SPDX-License-Identifier: AGPL-3.0-only
"""Narrow, in-memory grants for Personal. No browser session or general action proxy."""
from dataclasses import dataclass, field
import json
import secrets
import time

from aiohttp import web

from moderation import ACTIVE, ReviewError, full_delete
from name_protection import KINDS as NAME_CASES
from rook_access import PAIR_SECONDS, SESSION_SECONDS
from room_members import MemberReview
from room_rules import PolicyReview

STAFF = {"moderator", "admin", "owner"}
LIMIT = 30


@dataclass
class Grant:
    group: int
    bot: str
    epoch: str
    secure: bool
    review: bool
    expires: float
    member: str = ""
    visible: dict = field(default_factory=dict)
    edit: bool = False
    policy: PolicyReview | None = None
    manage: bool = False
    record: MemberReview | None = None


def staff(member, gid):
    return (member.get("groupId") == gid and member.get("memberId")
            and member.get("memberRole") in STAFF and member.get("memberStatus") in ACTIVE
            and not member.get("blockedByAdmin"))


class RoomAccess:
    """All calls including issue and revoke run under the Guard lock."""

    def __init__(self, rook):
        self.rook = rook
        self.codes = {}
        self.sessions = {}

    def revoke(self, gid=None):
        for table in (self.codes, self.sessions):
            for key, grant in list(table.items()):
                if gid is None or grant.group == gid:
                    del table[key]

    def expire(self):
        now = time.monotonic()
        for table in (self.codes, self.sessions):
            for key, grant in list(table.items()):
                if (grant.expires <= now or grant.epoch != self.rook.token
                        or grant.group not in self.rook.groups):
                    del table[key]

    async def group(self, gid):
        r = self.rook
        if (r.demo or r.mode != "preview" or gid not in r.groups or r.mod.api is None
                or r.shutdown.is_set()):
            raise ReviewError("Guard is unavailable for this group.")
        chat = await r.mod.api.api_get_chat("group", gid, 1)
        info = chat["chatInfo"]
        g = info.get("groupInfo") or {}
        if (info.get("type") != "group" or info.get("groupChatScope") or g.get("groupId") != gid
                or g.get("businessChat") or g.get("useRelays") or not staff(g.get("membership", {}), gid)):
            raise ReviewError("Guard needs an active moderator role in this group.")
        return g

    async def manage(self, data, access):
        self.expire()
        gid = data.get("id")
        if type(gid) is not int:
            raise ReviewError("Choose a group.")
        if data["op"] == "revokeRoom":
            if data.get("confirm") is not True:
                raise ReviewError("Confirm disconnection.")
            self.revoke(gid)
            return True
        review = data.get("review", False)
        edit = data.get("editRules", False)
        manage = data.get("manageMembers", False)
        remote = data.get("remote", False)
        if (type(edit) is not bool or type(manage) is not bool or ((edit or manage) and not review)
                or type(review) is not bool or type(remote) is not bool or (remote and not access.origin)
                or (review and data.get("confirm") is not True)):
            raise ReviewError("Check the requested access.")
        g = await self.group(gid)
        self.revoke(gid)
        code = secrets.token_urlsafe(24)
        self.codes[code] = Grant(gid, g["membership"]["memberId"], self.rook.token,
                                 remote, review, time.monotonic() + PAIR_SECONDS, edit=edit, manage=manage)
        return {"url": access.origin if remote else access.local, "code": code,
                "seconds": PAIR_SECONDS, "review": review, "editRules": edit, "manageMembers": manage}

    async def dispatch(self, key, secure, data):
        self.expire()
        op = data.get("op")
        if op == "pair":
            grant = self.codes.get(key)
            if not grant or grant.secure != secure or set(data) != {"op"}:
                raise web.HTTPUnauthorized()
            del self.codes[key]
            session = secrets.token_urlsafe(32)
            # No reviews at this stage. Personal checks the bot's group membership
            # against its own roster before it supplies a member ID for this group.
            self.sessions[session] = grant
            return {"session": session, "bot": grant.bot}
        grant = self.sessions.get(key)
        if not grant or grant.secure != secure:
            raise web.HTTPUnauthorized()
        if op == "disconnect":
            del self.sessions[key]
            return {"disconnected": True}
        fields = {"op", "member"}
        if op == "inbox":
            fields.add("before")
        elif op in ("record", "applyMember"):
            if not grant.manage or not grant.review:
                raise web.HTTPForbidden()
            fields.update(("choice", "live", "confirm", "reason") if op == "applyMember" else ("target",))
        elif op in ("policy", "previewLimit", "applyPolicy"):
            if not grant.edit or not grant.review:
                raise web.HTTPForbidden()
            if op == "applyPolicy":
                fields.update(("choice", "live", "confirm"))
            elif op == "previewLimit":
                fields.update(("choice", "value"))
        elif op in ("keep", "remove"):
            fields.update(("id", "version", "confirm", "fullDelete"))
            if not grant.review:
                raise web.HTTPForbidden()
        else:
            raise web.HTTPForbidden()
        if data.keys() - fields:
            raise web.HTTPBadRequest()
        gid, member = grant.group, data.get("member")
        if (not isinstance(member, str) or not 1 <= len(member) <= 256
                or (grant.member and member != grant.member) or member == grant.bot):
            raise web.HTTPForbidden()
        try:
            g = await self.group(gid)
        except ReviewError:
            self.revoke(gid)
            raise web.HTTPUnauthorized() from None
        roster = await self.rook.mod.api.api_list_members(gid)
        actor = next((m for m in roster if m.get("memberId") == member and staff(m, gid)), None)
        if (g["membership"]["memberId"] != grant.bot or not actor
                or ((grant.edit or grant.manage) and actor["memberRole"] not in ("owner", "admin"))):
            del self.sessions[key]
            raise web.HTTPForbidden()
        if grant.expires <= time.monotonic():
            del self.sessions[key]
            raise web.HTTPUnauthorized()
        if not grant.member:
            grant.member = member
            grant.expires = time.monotonic() + SESSION_SECONDS
        record, grant.record = grant.record, None
        if op in ("record", "applyMember"):
            grant.visible.clear()
            grant.policy = None
            if op == "applyMember":
                if not record:
                    raise ReviewError("Review the member first.")
                await record.apply(self.rook, g, actor, roster, data, grant.expires)
                return {"handled": True}
            grant.record, result = MemberReview.build(self.rook, g, actor, roster, data.get("target"))
            return result
        if op == "inbox":
            grant.policy = None
            return self.inbox(g, grant, data.get("before"))
        if op in ("policy", "previewLimit", "applyPolicy"):
            grant.visible.clear()
            previous, grant.policy = grant.policy, None
            if op == "previewLimit":
                if not previous:
                    raise ReviewError("Review the rules first.")
                result = previous.preview_limit(self.rook.mod, g, actor, data)
                grant.policy = previous
                return result
            if op == "applyPolicy":
                if not previous:
                    raise ReviewError("Review the rules first.")
                await previous.apply(self.rook, g, actor, data)
            grant.policy, result = PolicyReview.build(self.rook.mod, g, actor)
            return result
        ident, revision = data.get("id"), data.get("version")
        if type(ident) is not int or not 0 < ident < 2**63 or type(revision) is not int:
            raise web.HTTPBadRequest()
        shown = grant.visible.get(ident)
        if (not shown or shown["version"] != revision or not shown[op]
                or (op == "remove" and (shown["armed"] is not self.rook.mod.live_session.get(gid)
                                        or shown["full"] != full_delete(g)))):
            raise ReviewError("Refresh this review.")
        # The caller never chooses the group. Never return the general admin state.
        row = self.rook.mod.inbox.db.execute(
            "SELECT kind, revision FROM cases WHERE gid=? AND id=? AND status='pending'",
            (gid, ident)).fetchone()
        if not row or row["kind"] in NAME_CASES or row["revision"] != revision:
            raise ReviewError("Review changed. Refresh this inbox.")
        if data.get("confirm") is not True:
            raise ReviewError("Confirm the review.")
        if op == "remove" and (gid not in self.rook.mod.live
                               or data.get("fullDelete") is not full_delete(g)):
            raise ReviewError("Moderation changed. Refresh this inbox.")
        await self.rook.action(dict(op=op, id=ident, version=revision, confirm=True,
                                    fullDelete=full_delete(g)))
        grant.visible.pop(ident, None)
        return {"handled": True}

    def inbox(self, g, grant, before):
        if before is not None and (type(before) is not int or not 0 < before < 2**63):
            raise web.HTTPBadRequest()
        gid = grant.group
        db = self.rook.mod.inbox.db
        rows = db.execute("""
            SELECT id, revision, author, body, reason, kind, targets, mid FROM cases
            WHERE gid=? AND status='pending' AND id<? ORDER BY id DESC LIMIT ?
        """, (gid, before or 2**63-1, LIMIT+1)).fetchall()
        live = gid in self.rook.mod.live
        result = []
        for row in rows[:LIMIT]:
            can_keep = grant.review and row["kind"] not in NAME_CASES
            count = len(json.loads(row["targets"]))
            result.append(dict(id=str(row["id"]), version=row["revision"],
                               author=row["author"], body=row["body"], reason=row["reason"],
                               copies=count, keep=can_keep,
                               remove=bool(can_keep and live and count and row["mid"])))
        grant.visible = {int(c["id"]): dict(version=c["version"], keep=c["keep"],
                                            remove=c["remove"], armed=self.rook.mod.live_session.get(gid),
                                            full=full_delete(g)) for c in result}
        inbox = dict(live=live, review=grant.review, fullDelete=full_delete(g),
                     more=len(rows) > LIMIT, cases=result)
        if grant.edit:
            inbox["editRules"] = True
        if grant.manage:
            inbox["manageMembers"] = True
        return inbox

    async def endpoint(self, request):
        # Native POSTs have no browser credentials, no cookies and no URL arguments.
        header = request.headers.get("Authorization", "")
        if (not header.startswith("Vena-Room ") or request.content_type != "application/json"
                or request.query_string or request.content_length is None or request.content_length > 2048
                or "Origin" in request.headers or "Cookie" in request.headers):
            raise web.HTTPUnauthorized()
        try:
            data = await request.json()
        except (ValueError, RecursionError):
            raise web.HTTPBadRequest() from None
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        async with self.rook.lock:
            try:
                result = await self.dispatch(header[10:], request.secure, data)
            except web.HTTPException:
                raise
            except ReviewError:
                return web.json_response({"message": "Refresh this group."}, status=409)
            except Exception:
                return web.json_response({"message": "Guard unavailable."}, status=503)
        return web.json_response(result)
