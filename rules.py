# SPDX-License-Identifier: AGPL-3.0-only
"""Per-group rules. No URL requests, file transfers or third-party classifiers."""
from collections import defaultdict, deque
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
import re
import time
import unicodedata
from urllib.parse import urlsplit

from disguises import Disguises


class ReviewError(Exception):
    """A safe, actionable error that can be shown in the browser."""


DEFAULTS = {
    "words": [], "words_action": "review", "word_disguises": "review", "word_block_for": 3600,
    "allowed": [], "blocked": [], "only": False, "sites_action": "review",
    "links_action": "off", "lure_action": "review", "sites_block_for": 3600,
    "limit": 0, "seconds": 30, "rate_action": "review", "rate_block_for": 3600,
    "wait_minutes": 0,
    # Existing selective limits remain until the group explicitly replaces them.
    "hours": 0, "new_links": True, "new_files": True, "new_action": "review", "new_block_for": 3600,
    "protect_staff": True, "reserved_names": [], "name_disguises": "review", "name_action": "ban",
    "name_grace": 600, "name_block_for": -1,
    "images": "off", "files": "off", "extensions": [], "max_mb": 0, "file_action": "review",
    "media_block_for": 3600, "flood": "remove", "repeat_action": "review", "flood_block_for": 3600,
    "repeat_count": 4, "repeat_seconds": 30,
    "similar_action": "off", "similar_block_for": 3600, "similar_count": 3, "similar_seconds": 60,
    "raid": 0, "raid_seconds": 60, "raid_minutes": 30, "raid_approval": False,
    "raid_wait": 0, "raid_alerts": True, "coordinated": False,
    "escalate": False, "escalation_steps": ["warn","ban_3600","repeat"],
    "escalation_mode": "shared", "escalation_custom": {}, "escalation_skip": [], "escalation_warn": [],
    "offense_days": 7, "offense_seconds": 30, "expire_days": 0,
}
DURATIONS = {300: "5 minutes", 3600: "1 hour", 86400: "1 day", 604800: "7 days", 0: "Permanent"}
STEP_ACTIONS = {"warn","strike"} | {f"ban_{n}" for n in DURATIONS if n}
STEP_RULES = {
    "words": ("words_action","Blocked words"), "disguised": ("word_disguises","Disguised words"),
    "links": ("links_action","All links"), "link": ("lure_action","Suspicious links"),
    "site": ("sites_action","Restricted domains"), "rate": ("rate_action","Message speed"),
    "flood": ("flood","Identical links"), "repeat": ("repeat_action","Identical text"),
    "similar": ("similar_action","Similar messages"), "images": ("images","Images"),
    "files": ("files","Other attachments"), "file": ("file_action","File type or size"),
    "new": ("new_action","Legacy new member filter"),
}


def escalation_rules(c):
    conditions = {"words":c["words"], "disguised":c["words"], "site":c["only"] or c["blocked"],
                  "rate":c["limit"], "file":c["extensions"] or c["max_mb"], "new":c["hours"]}
    return {key:label for key,(setting,label) in STEP_RULES.items()
            if c[setting] in ("warn","remove") and conditions.get(key,True)}


def counts_for_escalation(c, source, action):
    """Existing removals count by default. A warning needs explicit opt-in."""
    if not c["escalate"] or source not in STEP_RULES or c[STEP_RULES[source][0]] != action:
        return False
    if action == "warn":
        return source in c["escalation_warn"]
    return action == "remove" and source not in c["escalation_skip"]


def steps_for(c, source):
    if c["escalation_mode"] == "per_rule" and source in c["escalation_custom"]:
        return c["escalation_custom"][source]
    return c["escalation_steps"]


def next_offense(c, source, count, last, now):
    if last is not None and now-last < c["offense_seconds"]:
        return None
    steps = steps_for(c, source)
    step = steps[min(count,2)]
    return steps[1] if step == "repeat" else step


def simulate_escalation(config, scenario, source, other=None):
    """A hypothetical member and clock. No contact with the group or discipline ledger."""
    c = validate(config)
    available = escalation_rules(c)
    if not isinstance(source,str) or source not in available:
        raise ReviewError("Choose a rule set to Warn or Remove.")
    c["escalate"] = True  # Allow trying the draft before enabling it.
    if not counts_for_escalation(c, source, c[STEP_RULES[source][0]]):
        return {"effects":[], "excluded":True}
    if scenario == "mixed":
        if not isinstance(other,str) or other not in available or other == source:
            raise ReviewError("Choose two different rules.")
        if not counts_for_escalation(c, other, c[STEP_RULES[other][0]]):
            raise ReviewError("Choose a second rule that counts toward escalation.")
    times = {"burst":[i/2 for i in range(10)], "separate":[0,0,0], "daily":[0,86400,172800], "mixed":[0,0]}
    if not isinstance(scenario,str) or scenario not in times:
        raise ReviewError("Choose a test scenario.")
    now = blocked_until = 0
    marks, effects = [], []
    for index,instant in enumerate(times[scenario]):
        rule = other if scenario == "mixed" and index == 1 else source
        if scenario in ("separate","mixed"):
            now = max(now + c["offense_seconds"], blocked_until)
        else:
            now = instant
        if now < blocked_until:
            continue
        marks = [(t,k) for t,k in marks if not c["offense_days"] or now-t < c["offense_days"]*86400]
        count = len(marks) if c["escalation_mode"] == "shared" else sum(k==rule for _,k in marks)
        action = next_offense(c,rule,count,marks[-1][0] if marks else None,now)
        if not action:
            continue
        effects.append(action)
        marks.append((now,rule))
        if action.startswith("ban_"):
            blocked_until = now+int(action[4:])
        elif action=="kick":
            break
    return {"effects":effects}
POST_ACTIONS = {"off": "Off", "review": "Review", "warn": "Warn", "remove": "Remove",
                "remove_warn": "Remove + Warn", "remove_strike": "Remove + Strike", "remove_block": "Remove + Block"}
ACTION_PRIORITY = {action: index for index, action in enumerate(POST_ACTIONS)}
RULE_KEYS = {"disguised": "words", "site": "sites", "link": "lure", "repeat": "flood"}
RULE_LABELS = {
    "words": "Blocked words", "disguised": "Disguised spelling", "site": "Blocked domains",
    "links": "All links", "wait": "Posting wait",
    "link": "Suspicious links", "rate": "Message speed", "new": "New members",
    "coordinated": "Coordinated spam", "media": "Images & files", "similar": "Similar messages",
    "flood": "Identical links", "repeat": "Identical text",
}
NAME_ACTIONS = {"off": "Off", "review": "Review", "warn": "Warn in group", "ban": "Block posting",
                "warn_ban": "Warn then block", "kick": "Remove member"}
REMOVALS = {"remove", "remove_warn", "remove_strike", "remove_block"}
NAME_RULES = ("protect_staff", "reserved_names", "name_disguises", "name_action", "name_grace", "name_block_for")


def block_length(seconds):
    if seconds == -1:
        return "until renamed"
    return "for " + DURATIONS[seconds] if seconds else "until lifted"


def post_duration(config, kind):
    rule = RULE_KEYS.get(kind, kind)
    section = {"words": "word", "links": "sites", "lure": "sites"}.get(rule, rule)
    return config[section + "_block_for"]


def plan(config, action, *, names=False, kind="words"):
    if action in ("review", "off"):
        return ""
    title = (NAME_ACTIONS if names else POST_ACTIONS)[action] + " in Live"
    if action == "remove_block":
        return title + " · " + block_length(post_duration(config, kind))
    if action in ("ban", "warn_ban"):
        if action == "warn_ban":
            title += f" · {config['name_grace'] // 60} min to rename"
        title += " · " + block_length(config["name_block_for"])
    return title


ATTACHMENTS = {"image", "file", "video", "voice"}
POSTS = ATTACHMENTS | {"text", "link", "chat"}
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
WEB = re.compile(
    r"(?:https?://|simplex:/)[^\s<>]+|"
    r"(?<![\w@.-])(?:[\w-]+\.)+(?:xn--[\w-]+|[^\W\d_]{2,63})(?![\w-]|\.\w)(?:[/?#][^\s<>]*)?",
    re.I,
)


def clean(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


def hostname(value):
    try:
        if "://" not in value:
            value = "//" + value
        host = (urlsplit(value).hostname or "").rstrip(".").encode("idna").decode().lower()
        return host if len(host) <= 253 and DOMAIN.fullmatch(host) else None
    except (UnicodeError, ValueError):
        return None


def protection_role(config):
    if config.get("raid_approval"):
        return "admission"
    return "role" if config.get("raid_wait") else "live"


def rule_role(config):
    if config.get("raid") and protection_role(config) != "live":
        return protection_role(config)
    return "kick" if needs_admin(config) else "live"


def needs_admin(config):
    if config.get("wait_minutes") or ("kick" in (config.get("name_action"), config.get("name_disguises"))
            and (config.get("protect_staff", True) or config.get("reserved_names"))):
        return True
    return config["escalate"] and any(
        counts_for_escalation(config,key,config[STEP_RULES[key][0]]) and "kick" in steps_for(config,key)
        for key in escalation_rules(config))


def wait_duration(minutes):
    for amount, unit in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes % amount == 0:
            n = minutes // amount
            return f"{n} {unit}" + ("" if n == 1 else "s")


def migrate(raw):
    raw = raw.copy()
    if "kick" in raw or "ban_for" in raw:
        kick, seconds = raw.pop("kick",False), raw.pop("ban_for",3600)
        if (type(kick) is not bool or type(seconds) is not int or not seconds or seconds not in DURATIONS
                or (kick and not raw.get("escalate"))):
            raise ReviewError("Check escalation settings.")
        raw.setdefault("escalation_steps",["warn",f"ban_{seconds}","kick" if kick else "repeat"])
        raw.setdefault("offense_days",raw.get("expire_days",0))
    # Older surge rules applied a second link/file action. Never convert one
    # into permission to change group admission or member roles.
    legacy = raw.pop("raid_action", None)
    raw.pop("raid_block_for", None)
    if legacy is not None and (not isinstance(legacy,str) or legacy not in POST_ACTIONS):
        raise ReviewError("Check the old raid setting.")
    if legacy == "off":
        raw["raid"] = 0
    if "similar" in raw:
        old = raw.pop("similar")
        if type(old) is not bool:
            raise ReviewError("Check the similar message setting.")
        raw.setdefault("similar_action", "review" if old else "off")
    for key in ("images", "files"):
        if raw.get(key) == "allow":
            raw[key] = "off"
    if "lookalikes" in raw:
        old = raw.pop("lookalikes")
        if type(old) is not bool:
            raise ReviewError("Check the name protection setting.")
        raw["name_disguises"] = "review" if old else "off"
    # Previously "Enforce" inherited the exact match action. Copy it once.
    for key, exact in (("word_disguises", "words_action"), ("name_disguises", "name_action")):
        if raw.get(key) == "enforce":
            raw[key] = raw.get(exact, DEFAULTS[exact])
    return raw


def validate_steps(steps):
    if (not isinstance(steps,list) or len(steps)!=3 or any(not isinstance(step,str) or
            step not in (STEP_ACTIONS | {"repeat","kick"} if i==2 else STEP_ACTIONS)
            for i,step in enumerate(steps))):
        raise ReviewError("Choose three valid escalation actions.")
    return steps.copy()


def validate(raw):
    if not isinstance(raw, dict):
        raise ReviewError("Check your rule settings.")
    raw = migrate(raw)
    if raw.keys() - DEFAULTS.keys():
        raise ReviewError("Unknown rule. Refresh and try again.")
    result = {**DEFAULTS, **raw}
    bounds = {"limit": (0, 200), "seconds": (1, 300), "hours": (0, 720), "wait_minutes": (0, 43200), "max_mb": (0, 10240),
              "repeat_count": (2, 20), "repeat_seconds": (1, 300),
              "similar_count": (2, 20), "similar_seconds": (1, 300),
              "raid": (0,200), "raid_seconds": (1,300), "raid_minutes": (1,1440),
              "raid_wait": (0,43200), "expire_days": (0,365), "offense_days": (0,365),
              "offense_seconds": (30,3600)}
    for key, default in DEFAULTS.items():
        val = result[key]
        if type(val) is not type(default):
            raise ReviewError("Check your rule settings.")
        if key=="escalation_mode":
            if val not in ("shared", "per_rule"):
                raise ReviewError("Choose Shared or Per rule.")
        elif key=="escalation_steps":
            result[key]=validate_steps(val)
        elif key=="escalation_custom":
            if val.keys()-STEP_RULES.keys():
                raise ReviewError("Choose a message rule for custom escalation.")
            result[key]={source:validate_steps(steps) for source,steps in val.items()}
        elif key in ("escalation_skip", "escalation_warn"):
            if len(val)>len(STEP_RULES) or any(not isinstance(k,str) or k not in STEP_RULES for k in val):
                raise ReviewError("Check which rules count.")
            result[key]=list(dict.fromkeys(val))
        elif key in bounds:
            lo, hi = bounds[key]
            if not lo <= val <= hi:
                raise ReviewError(f"Choose a value from {lo} to {hi}.")
        elif isinstance(default, str):
            modes = NAME_ACTIONS if key in ("name_action", "name_disguises") else POST_ACTIONS
            if val not in modes:
                raise ReviewError("Choose a valid action.")
        elif isinstance(default, list):
            if len(val) > 150:
                raise ReviewError("Use up to 150 entries per list.")
            entries = []
            for item in val:
                if not isinstance(item, str) or len(item) > 253:
                    raise ReviewError("Keep each entry under 254 characters.")
                if key == "reserved_names":
                    item = item.strip()
                    if any(unicodedata.category(ch) in {"Cc", "Cs"} for ch in item):
                        raise ReviewError("Enter one reserved name per line.")
                    if not clean(item):
                        continue
                else:
                    item = clean(item)
                if not item:
                    continue
                if key in ("allowed", "blocked"):
                    if any(c in item for c in "/:@?#*\\ "):
                        raise ReviewError("Enter domains only, like example.com.")
                    item = hostname(item)
                    if not item:
                        raise ReviewError("Check the domain names.")
                if key == "extensions":
                    item = item.lstrip(".")
                    if not re.fullmatch(r"[a-z0-9]{1,15}", item):
                        raise ReviewError("Enter file types like zip or exe.")
                if item not in entries:
                    entries.append(item)
            result[key] = entries
    if (any(key.endswith("_block_for") and key != "name_block_for" and value not in DURATIONS
            for key, value in result.items()) or result["name_block_for"] not in (*DURATIONS, -1)
            or result["name_grace"] not in (300, 600, 900, 1800, 3600)):
        raise ReviewError("Choose a valid rename deadline and block duration.")
    if result["raid"]==1:
        raise ReviewError("Set at least two joins or 0 to switch off.")
    if set(result["blocked"]) & set(result["allowed"]):
        raise ReviewError("A domain can’t be both allowed and blocked.")
    if result["sites_action"] != "off" and result["only"] and not result["allowed"]:
        raise ReviewError("Add at least one allowed domain.")
    if result["wait_minutes"]:
        result.update(hours=0, new_action="off")
    if result["new_action"] != "off" and result["hours"] and not (result["new_files"] or result["new_links"]):
        raise ReviewError("Choose links or attachments for new members.")
    return result


@dataclass(frozen=True)
class LinkCheck:
    present: bool
    trusted: bool
    blocked: str | None
    unlisted: str | None


def detect_links(item, config):
    """Inspect the post and SimpleX link targets locally, without following links."""
    content = item["content"]["msgContent"]
    candidates = [m.group().rstrip(".,!?;:…،؛؟)]}>'\"") for m in WEB.finditer(clean(content.get("text", "")))]
    candidates.append((content.get("preview") or {}).get("uri"))
    chat = content.get("chatLink") or {}
    candidates.append(chat.get("connLink") or chat.get("invLink"))
    for fragment in item.get("formattedText") or ():
        fmt = fragment.get("format") or {}
        target = fmt.get("linkUri") or fmt.get("simplexUri")
        candidates.append(fragment.get("text") if fmt.get("type") == "uri" else target)
    hosts = {hostname(value) for value in candidates if value}
    # A link without a usable domain must not inherit trust from a different URL.
    unknown = None in hosts
    hosts.discard(None)
    linked = bool(hosts or unknown or content["type"] in ("link", "chat") or item["meta"].get("hasLink"))
    blocked = min((h for h in hosts if listed(h, config["blocked"])), default=None)
    unlisted = min((h for h in hosts if not listed(h, config["allowed"])), default=None)
    trusted = bool(hosts) and not (unknown or blocked or unlisted)
    return LinkCheck(linked, trusted, blocked, unlisted)


def listed(host, names):
    return any(host == n or host.endswith("." + n) for n in names)


def description(item):
    content = item["content"]["msgContent"]
    text = content.get("text", "").strip()
    kind = content["type"]
    if kind not in ATTACHMENTS:
        return text
    file = item.get("file") or {}
    fields = [kind.capitalize(), file.get("fileName", "")]
    if file.get("fileSize") is not None:
        size = file["fileSize"]
        fields.append(f"{size/1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size/1024))} KB")
    return " · ".join(s for s in fields if s) + ("\n" + text if text else "")


def signature(item):
    """Bind a removal to the reviewed content and attachment, never to the local path."""
    content = item["content"]["msgContent"]
    if content["type"] == "text" and not item.get("formattedText"):
        return content.get("text", "").strip()
    file = item.get("file") or {}
    return json.dumps([content, item.get("formattedText"), file.get("fileId"),
                       file.get("fileName"), file.get("fileSize")], sort_keys=True)


@dataclass(frozen=True)
class Match:
    kind: str
    reason: str
    action: str
    label: str = ""
    source: str = ""

    def priority(self, config):
        duration = 0
        if self.action == "remove_block":
            # Zero means until lifted, longer than every timed block.
            duration = post_duration(config, self.kind) or float("inf")
        return ACTION_PRIORITY[self.action], duration

    def summary(self, config):
        action = POST_ACTIONS[self.action]
        if self.action == "warn" and counts_for_escalation(config, self.source or self.kind, self.action):
            action = "Escalate · Keep message"
        if self.action == "remove_block":
            seconds = post_duration(config, self.kind)
            action += " · " + (DURATIONS[seconds] if seconds else "Until lifted")
        return {"rule": self.label or RULE_LABELS[self.kind], "action": action, "reason": self.reason}


class BlockedWords:
    def __init__(self, config):
        self.action = config["words_action"]
        self.mode = config["word_disguises"]
        self.phrases = []
        for phrase in config["words"]:
            # Keep literal punctuation and whole-word boundaries for standard matches.
            pat = (r"(?<!\w)" if phrase[0].isalnum() else "") + re.escape(phrase)
            if phrase[-1].isalnum():
                pat += r"(?!\w)"
            self.phrases.append((phrase, re.compile(pat)))
        self.disguises = Disguises(config["words"]) if self.mode != "off" else None

    def check(self, *fields):
        # Never reclassify a literal as a disguise, even when exact matches are off.
        standard = [" ".join(unicodedata.normalize("NFC", s).casefold().split()) for s in fields]
        hits = []
        for phrase, pattern in self.phrases:
            if any(pattern.search(s) for s in standard):
                if not hits and self.action != "off":
                    hits.append(Match("words", f"Blocked phrase “{phrase}”", self.action))
                if not self.disguises:
                    return hits
                standard = [pattern.sub("\n", s) for s in standard]
        if self.disguises:
            matches = [hit for field in standard for s in field.split("\n") if (hit := self.disguises.find(s))]
            if matches:
                hit = max(matches, key=lambda m: m.clear)
                action = self.mode if hit.clear else "review"
                note = " Review only." if action == "review" else ""
                hits.append(Match("disguised", f"Resembles “{hit.target}”. {hit.detail}.{note}", action))
        return hits


class Rules:
    def __init__(self, db):
        self.db = db
        self.rates = defaultdict(deque)
        self.variants = {}
        self.joins = defaultdict(dict)
        self.campaigns = defaultdict(lambda: deque(maxlen=80))
        db.executescript("""
            CREATE TABLE IF NOT EXISTS policies (
                gid INTEGER PRIMARY KEY, config TEXT NOT NULL, revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS arrivals (
                gid INTEGER, mid INTEGER, joined REAL, PRIMARY KEY(gid, mid)
            );
        """)
        self.saved = {row["gid"]: (migrate(json.loads(row["config"])), row["revision"])
                      for row in db.execute("SELECT * FROM policies")}
        self.blocked_words = {}

    def get(self, gid):
        config, revision = self.saved.get(gid, ({}, 0))
        return {**DEFAULTS, **config}, revision

    def save(self, gid, raw, revision):
        if revision != self.get(gid)[1]:
            raise ReviewError("Rules changed in another tab. Open them again.")
        config = validate(raw)
        self.db.execute("INSERT OR REPLACE INTO policies VALUES (?,?,?)",
                        (gid, json.dumps(config), revision + 1))
        self.saved[gid] = config, revision + 1
        self.blocked_words.pop(gid, None)
        self.reset(gid)

    def reset(self, gid, mid=None):
        if mid is None:
            self.joins.pop(gid,None)
            self.campaigns.pop(gid,None)
        elif gid in self.campaigns:
            self.campaigns[gid]=deque((post for post in self.campaigns[gid] if post[1]!=mid),maxlen=80)
        for store in (self.rates,self.variants):
            for key in list(store):
                if key[0]==gid and (mid is None or key[1]==mid):
                    del store[key]

    def joined(self, gid, mid, when, now=None, armed=0):
        cur=self.db.execute("INSERT OR IGNORE INTO arrivals VALUES (?,?,?)", (gid, mid, when))
        config = self.get(gid)[0]
        threshold, seconds = config["raid"], config["raid_seconds"]
        now=time.time() if now is None else now
        if not threshold or not cur.rowcount or not max(armed,now-seconds)<=when<=now+2:
            return False
        window=self.joins[gid]
        for m,t in list(window.items()):
            if t<armed or t<=now-seconds:
                del window[m]
        window[mid]=when
        return len(window)>=threshold

    def coordinated(self, gid, mid, iid, text, sent, now, armed, linked):
        """One review per campaign. Never combine deletion targets across authors."""
        if not max(armed,now-60)<=sent<=now+2:
            return False
        value=" ".join(clean(text[:600]).split())
        if not value or (not linked and len(value)<20):
            return False
        history=self.campaigns[gid]
        if any(i==iid for _,_,i,_,_ in history):
            return False
        authors={mid}
        reported=False
        matcher=SequenceMatcher(None,"",value)
        for stamp,author,_,other,notified in history:
            if stamp<now-60 or abs(stamp-sent)>60:
                continue
            if other!=value:
                if min(len(value),len(other))<20:
                    continue
                matcher.set_seq1(other)
                if matcher.quick_ratio()<.86 or matcher.ratio()<.86:
                    continue
            authors.add(author)
            reported |= notified
        trigger=len(authors)>=3 and not reported
        history.append((sent,mid,iid,value,trigger))
        return trigger

    def similar(self,gid,mid,iid,text,sent,now,armed):
        config = self.get(gid)[0]
        count, seconds = config["similar_count"], config["similar_seconds"]
        if config["similar_action"] == "off" or not max(now-seconds,armed)<=sent<=now+2:
            return False
        normalized=" ".join(re.findall(r"\w+",clean(text[:600])))
        if len(normalized)<20:
            return False
        recent=self.variants.setdefault((gid,mid), deque(maxlen=max(10,count-1)))
        if any(i==iid for _,i,_ in recent):
            return False
        matcher=SequenceMatcher(None,"",normalized)
        matches=[]
        for t,_,other in recent:
            if t<now-seconds or abs(sent-t)>seconds:
                continue
            matcher.set_seq1(other)
            if matcher.quick_ratio()>=.86 and matcher.ratio()>=.86:
                matches.append(other)
        recent.append((sent,iid,normalized))
        return len(matches)>=count-1 and any(x!=normalized for x in matches)

    def prune(self, now):
        self.db.execute("DELETE FROM arrivals WHERE joined < ?", (now - 720 * 3600,))
        for key,events in list(self.variants.items()):
            if not events or events[-1][0]<now-self.get(key[0])[0]["similar_seconds"]:
                del self.variants[key]
        for gid,posts in list(self.campaigns.items()):
            if not posts or posts[-1][0]<now-60:
                del self.campaigns[gid]
        for key, events in list(self.rates.items()):
            if not events or events[-1][0] < now - 300:
                del self.rates[key]

    def check(self, gid, mid, item, sent, now, armed=0, skips=()):
        config, _ = self.get(gid)
        content = item["content"]["msgContent"]
        kind = content["type"]
        file = item.get("file") or {}
        name = clean(file.get("fileName", ""))
        links = detect_links(item, config)
        hits = []
        if config["words"] and "words" not in skips:
            if gid not in self.blocked_words:
                self.blocked_words[gid] = BlockedWords(config)
            hits.extend(self.blocked_words[gid].check(content.get("text", ""), file.get("fileName", "")))
        if links.blocked:
            hits.append(Match("site", f"Blocked domain · {links.blocked}", config["sites_action"]))
        elif config["only"] and links.unlisted:
            hits.append(Match("site", f"Outside the allowed list · {links.unlisted}",
                              config["sites_action"], "Unlisted domains"))

        # Trust applies only when every link is allowed. Independent rules still run.
        if links.present and not links.trusted and config["links_action"] != "off":
            hits.append(Match("links", "This post contains a link.", config["links_action"]))
        if config["hours"] and sent:
            arrival = self.db.execute("SELECT joined FROM arrivals WHERE gid=? AND mid=?", (gid, mid)).fetchone()
            if arrival and arrival[0] <= sent < arrival[0] + config["hours"] * 3600:
                if (links.present and config["new_links"]) or (kind in ATTACHMENTS and config["new_files"]):
                    hits.append(Match("new", f"Restricted during the first {config['hours']} h.", config["new_action"]))

        if kind in ATTACHMENTS:
            action = config["images" if kind == "image" else "files"]
            if action != "off":
                hits.append(Match("media", f"{kind.capitalize()} attachment", action,
                                  "Images" if kind == "image" else "Other attachments",
                                  "images" if kind == "image" else "files"))
            if name.rpartition(".")[2] in config["extensions"] and "." in name:
                hits.append(Match("media", "Restricted file type", config["file_action"], "File type", "file"))
            if config["max_mb"] and file.get("fileSize", 0) > config["max_mb"] * 1048576:
                hits.append(Match("media", f"Larger than {config['max_mb']} MB", config["file_action"], "File size","file"))

        limit, seconds = config["limit"], config["seconds"]
        if config["rate_action"] != "off" and "rate" not in skips and limit and max(armed, now - seconds) <= sent <= now + 2:
            window = self.rates[gid, mid]
            while window and window[0][0] <= now - seconds:
                window.popleft()
            iid = item["meta"]["itemId"]
            if not any(i == iid for _, i in window):
                window.append((sent, iid))
                if len(window) > limit:
                    window.popleft()
                    hits.append(Match("rate", f"Over {limit} messages in {seconds} seconds.", config["rate_action"]))
        return [h for h in hits if h.action != "off" and RULE_KEYS.get(h.kind, h.kind) not in skips], links
