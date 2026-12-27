# SPDX-License-Identifier: AGPL-3.0-only
"""One reviewed member per room session. Guard alone chooses the permitted changes."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import secrets
import time

from members import identity, mention
from moderation import ACTIVE, ORDINARY, ReviewError, label, role_issue
from rules import DURATIONS


def _profile(person):
    return (person.get("groupId"), person.get("groupMemberId"), person.get("memberId"),
            person.get("memberRole"), person.get("memberStatus"), person.get("blockedByAdmin"),
            label(person))


@dataclass
class MemberReview:
    target: str
    state: tuple
    choices: dict = field(default_factory=dict)

    @staticmethod
    def snapshot(rook, group, actor, person):
        gid = group["groupId"]
        mid = person.get("groupMemberId")
        bot = group["membership"]
        if (type(mid) is not int or person.get("groupId") != gid or not person.get("memberId")
                or person["memberId"] in (actor["memberId"], bot["memberId"])
                or mid in (actor["groupMemberId"], bot["groupMemberId"])
                or person.get("memberRole") not in ORDINARY or person.get("memberStatus") not in ACTIVE):
            raise ReviewError("Choose an active member.")
        row = rook.members.find(gid, mid)
        if row and row["identity"] != identity(person):
            raise ReviewError("Membership changed.")
        steps = rook.members.db.execute(
            "SELECT count(*) FROM discipline WHERE gid=? AND mid=? AND kind='step'", (gid, mid)
        ).fetchone()[0]
        record = (row["revision"], row["warnings"], row["strikes"], row["until"],
                  bool(row["name_block"])) if row else (0, 0, 0, None, False)
        return (record, steps, _profile(person), _profile(actor), _profile(bot),
                rook.mod.live_session.get(gid) if gid in rook.mod.live else None)

    @classmethod
    def build(cls, rook, group, actor, roster, target):
        if not isinstance(target, str) or not 1 <= len(target) <= 256:
            raise ReviewError("Choose a member.")
        person = next((m for m in roster if m.get("memberId") == target), None)
        if not person:
            raise ReviewError("Member unavailable.")
        review = cls(target, cls.snapshot(rook, group, actor, person))
        record, steps = review.state[:2]
        _, warnings, strikes, until, rename = record
        live = review.state[-1] is not None
        blocked = person.get("blockedByAdmin")
        status = ""
        if type(blocked) is not bool:
            status = "Block status unavailable"
        elif blocked and until is None:
            status = "Blocked outside Guard"
        elif until is not None:
            if not blocked:
                status = "Check the block in Guard"
            elif rename:
                status = "Blocked until renamed · Manage in Guard"
            elif until:
                status = datetime.fromtimestamp(until, timezone.utc).strftime("Blocked until %d %b %Y, %H:%M UTC")
            else:
                status = "Blocked until lifted"
        choices = []

        def offer(action, title, hint, duration=None):
            if not live or role_issue(group["membership"]["memberRole"], action):
                return
            token = secrets.token_urlsafe(16)
            review.choices[token] = (action, duration)
            choices.append(dict(label=title, hint=hint, token=token, warning=action == "warn",
                                block=action == "ban"))

        offer("warn", "Warn in group", "Guard will mention this member publicly.")
        offer("strike", "Add strike", "Record one strike privately. No message will be sent.")
        if warnings:
            offer("unwarn", "Undo warning", "Remove one warning from the record. The group message stays.")
        if strikes:
            offer("undo", "Undo strike", "Remove one active strike.")
        if steps:
            offer("resetSteps", "Reset escalation", "Clear steps across all rules. Warnings and strikes stay.")
        if blocked is False and until is None:
            for seconds, duration in DURATIONS.items():
                length = "for " + duration if seconds else "until lifted"
                offer("ban", "Block " + length, f"Stop this member posting {length}. They can still read.", seconds)
        elif blocked is True and until is not None and not rename:
            offer("lift", "Lift block", "End Guard’s block. Group permissions still apply.")
        return review, dict(name=label(person), live=live, warnings=warnings, strikes=strikes,
                            steps=steps, status=status, choices=choices)

    async def apply(self, rook, group, actor, roster, request, expires):
        token = request.get("choice")
        selected = self.choices.get(token) if isinstance(token, str) else None
        if (not selected or request.get("confirm") is not True or request.get("live") is not True
                or self.state[-1] is None):
            raise ReviewError("Confirm the member action.")
        action, duration = selected
        if action != "warn" and "reason" in request:
            raise ReviewError("Unexpected warning.")
        person = next((p for p in roster if p.get("memberId") == self.target), None)
        if not person or self.snapshot(rook, group, actor, person) != self.state:
            raise ReviewError("Review this member again.")

        def verify(fresh, members, author):
            current = next((m for m in members if m.get("memberId") == actor["memberId"]), None)
            if (not current or time.monotonic() >= expires or rook.shutdown.is_set()
                    or self.snapshot(rook, fresh, current, author) != self.state):
                raise ReviewError("Review this member again.")

        await rook.members.act(group["groupId"], dict(
            mid=person["groupMemberId"], identity=identity(person), revision=self.state[0][0],
            action=action, duration=duration, reason=request.get("reason"), mention=mention(person),
            confirm=True), verify=verify)
