# SPDX-License-Identifier: AGPL-3.0-only
"""Offer specific changes to a paired group. Never accept a client-supplied policy."""
from dataclasses import dataclass
import secrets

from moderation import REQUIRED_ROLES, full_delete, role_issue
from rules import (
    DURATIONS, NAME_ACTIONS, POST_ACTIONS, STEP_RULES, ReviewError, block_length,
    counts_for_escalation, post_duration, rule_role, steps_for, wait_duration,
)

ON_OFF = {False: "Off", True: "On"}
LIMITS = {
    "limit": ("Speed limit", (0, 3, 5, 10, 15, 20, 30), "posts"),
    "seconds": ("Speed window", (5, 10, 15, 30, 60, 120), "sec"),
    "repeat_count": ("Repeat limit", (2, 3, 4, 5, 8, 10), "posts"),
    "repeat_seconds": ("Repeat window", (5, 10, 15, 30, 60, 120), "sec"),
    "similar_count": ("Similar post limit", (2, 3, 4, 5, 8, 10), "posts"),
    "similar_seconds": ("Similarity window", (10, 30, 60, 120, 300), "sec"),
    "wait_minutes": ("Wait before posting", (0, 1, 5, 10, 15, 30, 60), "min"),
    "raid": ("Raid trigger", (0, 3, 5, 10, 20, 50), "joins"),
    "raid_minutes": ("Protection time", (5, 10, 15, 30, 60, 120), "min"),
    "raid_seconds": ("Join window", (10, 20, 30, 60, 120), "sec"),
    "raid_wait": ("Wait during raids", (0, 1, 5, 10, 15, 30, 60), "min"),
    "max_mb": ("File size limit", (0, 1, 5, 10, 20, 50, 100), "MB"),
    "offense_seconds": ("Cooldown", (30, 60, 120, 300, 600), "sec"),
    "offense_days": ("Forget offenses after", (0, 1, 7, 14, 30, 90), "days"),
    "expire_days": ("Expire strikes after", (0, 1, 7, 14, 30, 90), "days"),
}
OTHER = {
    "protect_staff": ("Protect staff names", ON_OFF),
    "name_action": ("Reserved names", NAME_ACTIONS),
    "name_disguises": ("Lookalike names", NAME_ACTIONS),
    "coordinated": ("Coordinated spam", ON_OFF),
    "raid_approval": ("Approve new members", ON_OFF),
    "raid_alerts": ("Raid alerts", ON_OFF),
    "escalate": ("Escalation", ON_OFF),
    "escalation_mode": ("Count offenses", {"shared": "Shared", "per_rule": "Per rule"}),
}
# Each section keeps the trigger next to the action it controls.
AREAS = {
    "Links": ("links", "link", "site"),
    "Spam": ("rate", "limit", "seconds", "flood", "repeat", "repeat_count", "repeat_seconds",
             "similar", "similar_count", "similar_seconds", "coordinated"),
    "Words and names": ("words", "disguised", "protect_staff", "name_action", "name_disguises"),
    "Files": ("images", "files", "file", "max_mb"),
    "New members": ("wait_minutes", "new"),
    "Raids": ("raid", "raid_seconds", "raid_minutes", "raid_approval", "raid_wait", "raid_alerts"),
    "Escalation": ("escalate", "escalation_mode", "offense_seconds", "offense_days", "expire_days"),
}


def fields(config):
    for area, keys in AREAS.items():
        for key in keys:
            if key == "new" and not config["hours"]:
                continue
            if key in STEP_RULES:
                field, label = STEP_RULES[key]
                values = POST_ACTIONS
            elif key in LIMITS:
                field = key
                label, presets, unit = LIMITS[key]
                values = {v: f"{v} {unit}" if v else "Off" for v in sorted({*presets, config[key]})}
                if 0 in values and key in ("expire_days", "offense_days"):
                    values[0] = "Never"
            else:
                field = key
                label, values = OTHER[key]
            yield area, key, field, label, values


def consequence(config, key, value, full):
    if key in STEP_RULES:
        if value == "off":
            return "Ignore this rule. Other rules can still match."
        if value == "review":
            return "Send matches to the inbox for review."
        note = "Warn in the group." if value == "warn" else (
            "Request full deletion." if full else "Mark deleted. Members can reveal the original.")
        if value == "remove_block":
            source = "media" if key in ("images", "files", "file") else key
            note += " Block posting " + block_length(post_duration(config, source)) + "."
        elif value == "remove_warn":
            note += " Warn in the group."
        elif value == "remove_strike":
            note += " Add a strike."
        if counts_for_escalation(config, key, value):
            steps = steps_for(config, key)
            def name(step):
                if step.startswith("ban_"):
                    return "block " + DURATIONS[int(step[4:])]
                return {"kick": "remove member", "repeat": "repeat last"}.get(step, step)
            return ("Remove post. " if value == "remove" else "") + "Escalates · " + " → ".join(map(name, steps))
        return note
    if key == "wait_minutes" and value:
        return ("Make new members read-only for " + wait_duration(value) + "."
                + (" Replaces the older filter." if config["hours"] else ""))
    if key == "coordinated" and value:
        return "Review matching posts from three members in one minute."
    if key == "expire_days" and value:
        return "Older active strikes can expire as soon as you save, even in Preview."
    if key == "escalate" and value:
        return "Use the steps saved in Guard for participating rules. Later offenses may block posting or remove a member."
    if key == "raid_approval" and value:
        return "Require approval during a raid. Guard needs Owner."
    if key == "raid_wait" and value:
        return "Make new arrivals read-only during a raid. Guard needs Admin."
    if key in ("name_action", "name_disguises") and value in ("warn_ban", "ban", "kick"):
        return "Removes the member." if value == "kick" else "Block posting " + block_length(config["name_block_for"]) + "."
    if key == "escalation_mode":
        return "Count across rules." if value == "shared" else "Each rule counts separately."
    if key == "offense_seconds":
        return "One shared cooldown across all rules."
    return "Applies to this group only."


def inactive_reason(config, key):
    if key in ("words", "disguised") and not config["words"]:
        return "Add blocked words in Guard first."
    if key == "site" and not (config["only"] or config["blocked"]):
        return "Set restricted domains in Guard first."
    if key == "rate" and not config["limit"]:
        return "Set a speed limit first."
    if key == "file" and not (config["extensions"] or config["max_mb"]):
        return "Choose a size limit or file types first."
    if key in ("name_action", "name_disguises") and not (config["protect_staff"] or config["reserved_names"]):
        return "Protect staff or reserve names first."
    return ""


@dataclass
class PolicyReview:
    state: tuple
    choices: dict

    @staticmethod
    def snapshot(mod, group, actor):
        gid = group["groupId"]
        return (gid, mod.rules.get(gid)[1], gid in mod.live, mod.live_session.get(gid),
                group["membership"]["memberRole"], actor["memberRole"], full_delete(group))

    @classmethod
    def build(cls, mod, group, actor):
        current = cls.snapshot(mod, group, actor)
        review = cls(current, {})
        config, _ = mod.rules.get(group["groupId"])
        rows = []
        for area, key, field, label, values in fields(config):
            selected = config[field]
            choices = []
            for value, title in values.items():
                proposed = {**config, field: value}
                required = rule_role(proposed)
                issue = role_issue(group["membership"]["memberRole"], required)
                why = inactive_reason(proposed, key)
                if issue and not why and value != selected:
                    why = "Guard needs " + REQUIRED_ROLES[required].capitalize() + "."
                token = ""
                if value != selected and not why:
                    token = secrets.token_urlsafe(16)
                    review.choices[token] = (field, value)
                choices.append(dict(label=title, token=token, current=value == selected,
                                    hint=why or consequence(proposed, key, value, current[-1])))
            rows.append(dict(area=area, label=label, value=values[selected], choices=choices))
        return review, dict(live=current[2], rules=rows)

    async def apply(self, rook, group, actor, request):
        key = request.get("choice")
        change = self.choices.get(key) if isinstance(key, str) else None
        if (not change or request.get("confirm") is not True or request.get("live") is not self.state[2]
                or self.state != self.snapshot(rook.mod, group, actor)):
            raise ReviewError("Reopen the rules.")
        gid, revision, live = self.state[:3]
        config, _ = rook.mod.rules.get(gid)
        field, value = change
        config[field] = value
        await rook.action(dict(op="rules", id=gid, revision=revision, config=config, confirm=live))
