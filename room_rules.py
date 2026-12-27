# SPDX-License-Identifier: AGPL-3.0-only
"""Offer specific changes to a paired group. Never accept a client-supplied policy."""
from dataclasses import dataclass, field as data_field
import secrets

from moderation import REQUIRED_ROLES, full_delete, role_issue
from rules import (
    DURATIONS, NAME_ACTIONS, POST_ACTIONS, RULE_BOUNDS, STEP_RULES, ReviewError, block_length,
    counts_for_escalation, escalation_rules, post_duration, rule_role, steps_for, wait_duration,
)

ON_OFF = {False: "Off", True: "On"}
PENALTIES = {
    "warn": "Warn publicly", "strike": "Private strike",
    **{f"ban_{seconds}": f"Block for {duration}" for seconds, duration in DURATIONS.items() if seconds},
}
LATER = {"repeat": "Repeat second", **PENALTIES, "kick": "Remove member"}
TIMING = {"offense_seconds", "offense_days", "expire_days"}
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


def limit_label(key, value):
    if not value:
        return "Never" if key in ("offense_days", "expire_days") else "Off"
    return f"{value} {LIMITS[key][2]}"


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
                label, presets, _ = LIMITS[key]
                values = {v: limit_label(key, v) for v in sorted({*presets, config[key]})}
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
        return "Use the saved steps for rules that count. Later offenses may block posting or remove a member."
    if key == "raid_approval" and value:
        return "Require approval during a raid. Guard needs Owner."
    if key == "raid_wait" and value:
        return "Make new arrivals read-only during a raid. Guard needs Admin."
    if key in ("name_action", "name_disguises") and value in ("warn_ban", "ban", "kick"):
        return "Removes the member." if value == "kick" else "Block posting " + block_length(config["name_block_for"]) + "."
    if key == "escalation_mode":
        return ("Combine recent offenses. Use default steps and keep custom steps for later." if value == "shared"
                else "Count each rule separately and use its saved steps. The cooldown stays shared.")
    if key == "offense_seconds":
        return "During the cooldown, more posts from the same member can be removed but count only once."
    if key == "offense_days":
        return "Keep all offenses." if not value else "Only offenses within this period count toward the next step."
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


def penalty_rows(config, source=""):
    custom = config["escalation_custom"]
    field = "escalation_custom" if source else "escalation_steps"
    steps = custom[source] if source else config[field]
    for slot, label in enumerate(("First offense", "Second offense", "Third and later")):
        choices = []
        for action, title in (LATER if slot == 2 else PENALTIES).items():
            updated = steps.copy()
            updated[slot] = action
            value = {**custom, source: updated} if source else updated
            scope = "Only this rule." if source else "Applies to rules using the default steps."
            if action == "repeat":
                hint = f"Repeat the second step · {PENALTIES[steps[1]]}."
            elif action == "kick":
                hint = "Remove the member from the group. Guard needs Admin."
            elif action.startswith("ban_"):
                hint = f"Block posting for {DURATIONS[int(action[4:])]}."
            elif action == "strike":
                hint = "Record a strike without posting a warning."
            else:
                hint = "Post a warning in the group."
            choices.append((value, title, hint + " " + scope))
        yield label, field, choices


def escalation_fields(config):
    """Offer only edits to one participation flag or one step at a time."""
    for label, field, options in penalty_rows(config):
        yield "Default steps", "", "First, second and later", label, field, options
    separate = config["escalation_mode"] == "per_rule"
    custom = config["escalation_custom"]
    for source, rule in escalation_rules(config).items():
        warning = config[STEP_RULES[source][0]] == "warn"
        field = "escalation_warn" if warning else "escalation_skip"
        current = config[field]
        counts = (source in current) == warning
        changed = [k for k in current if k != source] if source in current else [*current, source]
        on = ("Use the next step instead of a regular warning." if warning
              else "Remove the post and use the next step.")
        off = "Keep warning without advancing." if warning else "Remove the post without advancing."
        if not config["escalate"]:
            on += " Turn on Escalation to start counting."
        if counts:
            summary = "Counts · " + ("Custom steps" if separate and source in custom else "Default steps")
        else:
            summary = "Doesn’t count · " + ("Warn only" if warning else "Remove only")
        section = "Rules that count"
        yield section, rule, summary, "Count toward escalation", field, [
            (changed if counts else current, "Off", off),
            (current if counts else changed, "On", on),
        ]
        if not (counts and separate):
            continue
        field = "escalation_custom"
        defaults = {k: v for k, v in custom.items() if k != source}
        local = custom if source in custom else {**custom, source: config["escalation_steps"].copy()}
        yield section, rule, summary, "Steps", field, [
            (defaults, "Group defaults", "Use the default steps. Any custom steps for this rule will be removed."),
            (local, "Custom", "Start with the group defaults and edit each step for this rule."),
        ]
        if source in custom:
            for label, field, options in penalty_rows(config, source):
                yield section, rule, summary, label, field, options


@dataclass
class PolicyReview:
    state: tuple
    choices: dict
    limits: dict = data_field(default_factory=dict)
    pending: str = ""

    @staticmethod
    def snapshot(mod, group, actor):
        gid = group["groupId"]
        return (gid, mod.rules.get(gid)[1], gid in mod.live, mod.live_session.get(gid),
                group["membership"]["memberRole"], actor["memberRole"], full_delete(group))

    def option(self, config, key, field, value, title, hint):
        selected = config[field] == value
        proposed = {**config, field: value}
        required = rule_role(proposed)
        issue = role_issue(self.state[4], required)
        why = inactive_reason(proposed, key)
        if issue and not why and not selected:
            why = "Guard needs " + REQUIRED_ROLES[required].capitalize() + "."
        token = ""
        if not selected and not why:
            token = secrets.token_urlsafe(16)
            self.choices[token] = (field, value)
        return dict(label=title, token=token, current=selected,
                    hint=why or hint or consequence(proposed, key, value, self.state[-1]))

    def preview_limit(self, mod, group, actor, request):
        # The caller can propose a number only for a range in its last review.
        # Keep one outstanding proposal and require a separate, ordinary save.
        ticket = request.get("choice")
        key = self.limits.get(ticket) if isinstance(ticket, str) else None
        value = request.get("value")
        if (not key or self.state != self.snapshot(mod, group, actor)
                or type(value) is not int or not RULE_BOUNDS[key][0] <= value <= RULE_BOUNDS[key][1]):
            raise ReviewError("Reopen the rules and check the limit.")
        config, _ = mod.rules.get(group["groupId"])
        self.choices.pop(self.pending, None)
        option = self.option(config, key, key, value, limit_label(key, value), "")
        self.pending = option["token"]
        return dict(live=self.state[2], source=ticket, option=option)

    @classmethod
    def build(cls, mod, group, actor):
        current = cls.snapshot(mod, group, actor)
        review = cls(current, {})
        config, _ = mod.rules.get(group["groupId"])

        def offer(area, key, field, label, options, **navigation):
            choices = []
            selected_label = ""
            for value, title, hint in options:
                choice = review.option(config, key, field, value, title, hint)
                if choice["current"]:
                    selected_label = title
                choices.append(choice)
            if key in LIMITS:
                token = secrets.token_urlsafe(16)
                review.limits[token] = key
                low, high = RULE_BOUNDS[key]
                navigation["limit"] = dict(token=token, low=low, high=high, unit=LIMITS[key][2])
            return dict(area=area, label=label, value=selected_label, choices=choices, **navigation)

        rows = []
        for area, key, field, label, values in fields(config):
            nav = dict(section="Timing", summary="Cooldown and expiry") if key in TIMING else {}
            rows.append(offer(area, key, field, label, ((v, t, "") for v, t in values.items()), **nav))
        # Older Personal clients read the original flat list. Keep nested
        # controls separate so equal step labels can never mix across rules.
        steps = [offer("Escalation", "", field, label, options, section=section,
                       subject=subject, summary=summary)
                 for section, subject, summary, label, field, options in escalation_fields(config)]
        return review, dict(live=current[2], rules=rows, steps=steps)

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
