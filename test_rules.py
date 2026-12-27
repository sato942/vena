# SPDX-License-Identifier: AGPL-3.0-only
"""Exercise policy and member actions against a fake SimpleX transport."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import Rook, simulate
from moderation import REQUIRED_ROLES, ReviewError, role_issue
from rules import Rules, validate
from test_rook import message


class RuleTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, rules, text, action, **options):
        result = await simulate(rules, {"kind": "text", "text": text, **options})
        self.assertEqual(result["action"], action, result)

    async def test_phrases_are_literal_and_unicode(self):
        c = {"words": ["BAD", "win a prize", "شراء الآن", "x.y", "a+b"]}
        for text in ["Bad!", "win   a PRIZE", "شراء الآن", "x.y", "A+b", "b\u200bad"]:
            await self.check(c, text, "Review")
        for text in ["badge", "xy", "aab"]:
            await self.check(c, text, "Allow")

    async def test_disguise_modes_and_whole_words(self):
        c = dict(words=["Tavros", "free gift", "Ann", "Rook"], words_action="remove")
        for mode, expected in [("off", "Allow"), ("review", "Review"), ("enforce", "Remove in Live")]:
            rules = dict(c, word_disguises=mode)
            await self.check(rules, "TAVROS!", "Remove in Live")
            for sample in ("T.4.v.r.0.$", "T@vr0$", "T a v r o s", "T\u200bavros", "Ｔａｖｒｏｓ",
                           "T_a_v_r_o_s", "R00k", "fr33 g!ft", "fr33 gift"):
                with self.subTest(mode=mode, sample=sample):
                    await self.check(rules, "Try " + sample + " now", expected)
            await self.check(rules, "T.4.v.r.0.$.pdf", expected, kind="file")
            for sample in ("Tаvros", "Távros", "Tavvvros", "T🔥avros", "ᴛᴀᴠʀᴏꜱ", "T\u20e3avros"):
                await self.check(rules, sample, "Allow" if mode == "off" else "Review")
            for sample in ("Joanne", "Rok", "Brook", "visit Tavro Springs", "rookery", "Tavros123"):
                await self.check(rules, sample, "Allow")
        await self.check(dict(c, words_action="review", word_disguises="enforce"), "T@vr0$", "Review")

    async def test_ambiguous_matches_and_combined_disguises(self):
        rules = dict(words=["hello", "goat", "spam", "cat", "شراء الآن"],
                     word_disguises="enforce", words_action="remove")
        for sample in ("he11o", "go at", "c@t", "شـراء الآن", "ѕ.p.4.m"):
            await self.check(rules, sample, "Review")
        for sample in ("$p@m", "s.p.4.m", "s\u200bp@M"):
            await self.check(rules, sample, "Remove in Live")
        await self.check(rules, "spammer", "Allow")
        for key in ("word_disguises", "name_disguises"):
            with self.assertRaises(ReviewError):
                validate({key: "always"})

    async def test_domain_boundaries_and_precedence(self):
        c = {"allowed":["trusted.example"], "blocked":["ads.trusted.example","banned.example"],
             "sites_action":"remove", "words":["never"]}
        await self.check(c, "Giveaway https://trusted.example/login", "Allow", count=4)
        await self.check(c, "Never https://trusted.example", "Review")
        await self.check(c, "ads.trusted.example", "Remove in Live")
        await self.check(c, "Visit banned.example.", "Remove in Live")
        await self.check(c, "Never https://banned.example!", "Remove in Live")
        await self.check(dict(c,only=True), "pic.jpg", "Allow", kind="image")
        await self.check(c, "https://trusted.example/a https://x.banned.example:443", "Remove in Live")
        await self.check(c, "notbanned.example", "Allow")
        await self.check(c, "banned.example.other", "Allow")
        await self.check(dict(c,only=True), "https://trusted.example.other", "Remove in Live")
        await self.check(dict(c,only=True), "https://trusted.example@outside.example", "Remove in Live")
        with self.assertRaises(ReviewError):
            validate({"allowed":["trusted.example"], "blocked":["trusted.example"]})

    async def test_all_links_is_opt_in_and_respects_domain_exceptions(self):
        await self.check({}, "Visit https://example.com", "Allow")
        await self.check({}, "Claim your prize https://example.com", "Review")
        await self.check({}, "Free gift example.com", "Review")
        cfg = dict(links_action="remove", allowed=["trusted.example"],
                   blocked=["ads.trusted.example"], sites_action="remove_warn")
        for post in ("https://example.com", "www.example.com/path", "visit example.com",
                     "https://trusted.example@outside.example", "simplex:/invitation#contact",
                     "https://trusted.example https://outside.example",
                     "trusted.example simplex:/contact#invite"):
            with self.subTest(post=post):
                await self.check(cfg, post, "Remove in Live")
        for post in ("Plain text", "user@example.com", "https://trusted.example", "trusted.example/news/photo.jpg",
                     "Free gift https://news.trusted.example"):
            await self.check(cfg, post, "Allow")
        await self.check(cfg, "ads.trusted.example", "Remove + Warn in Live")
        await self.check(dict(cfg, words=["urgent"]), "Urgent https://trusted.example", "Review")
        await self.check(dict(cfg, hours=1), "https://trusted.example", "Review", new=True)
        await self.check(dict(cfg, links_action="off", only=True), "outside.example", "Remove + Warn in Live")
        await self.check(cfg, "document.pdf", "Allow", kind="file")

    async def test_media(self):
        c={"extensions":[".exe"], "images":"review", "max_mb":5, "file_action":"remove"}
        await self.check(c, "pic.jpg", "Review", kind="image")
        await self.check(c, "a.EXE", "Remove in Live", kind="file")
        await self.check(c, "a.pdf", "Remove in Live", kind="file", mb=6)
        await self.check(c, "a.pdf", "Allow", kind="file", mb=5)

    async def test_limit_and_newcomers(self):
        c={"limit":3,"hours":12,"new_action":"remove"}
        await self.check(c, "x", "Allow", count=3)
        await self.check(c, "x", "Review", count=4)
        await self.check(c, "https://example.com", "Remove in Live", new=True)
        await self.check(c, "hello", "Allow", new=True)
        await self.check(c, "a.jpg", "Remove in Live", new=True,kind="image")
        await self.check(c, "a.jpg", "Allow", kind="image")

    async def test_spam_threshold_defaults_and_limits(self):
        old = validate(dict(limit=2, seconds=5, rate_action="remove", flood="remove", repeat_action="review"))
        self.assertEqual([old[k] for k in ("repeat_count","repeat_seconds","similar_count","similar_seconds")],
                         [4,30,3,60])
        for key,lo,hi in (("repeat_count",2,20), ("similar_count",2,20),
                          ("repeat_seconds",1,300), ("similar_seconds",1,300)):
            for value in (lo-1,hi+1,True,1.5):
                with self.assertRaises(ReviewError):
                    validate({key:value})
            for value in (lo,hi):
                self.assertEqual(validate({key:value})[key],value)
        config=dict(repeat_count=2,repeat_seconds=7,repeat_action="remove",flood="warn",
                    similar_count=4,similar_seconds=11,similar_action="review")
        text="Tickets for the garden party this weekend"
        await self.check(config,text,"Allow")
        await self.check(config,text,"Remove in Live",count=2)
        await self.check(config,"https://garden.example","Warn in Live",count=2)
        await self.check(config,text,"Allow",count=3,variations=True)
        await self.check(config,text,"Review",count=4,variations=True)
        await self.check(dict(config,similar_count=20),text,"Review",count=20,variations=True)

    async def test_post_action_matrix(self):
        link = "https://garden.example"
        examples = [
            ("sites_action", "sites", dict(blocked=["garden.example"]), link, {}),
            ("links_action", "sites", {}, link, {}),
            ("lure_action", "sites", {}, "Claim your prize " + link, {}),
            ("rate_action", "rate", dict(limit=2), "Hi", dict(count=3)),
            ("new_action", "new", dict(hours=2), link, dict(new=True)),
            ("images", "media", {}, "photo.jpg", dict(kind="image")),
            ("files", "media", {}, "document.pdf", dict(kind="file")),
            ("file_action", "media", dict(extensions=["exe"]), "app.exe", dict(kind="file")),
            ("file_action", "media", dict(max_mb=10), "app.zip", dict(kind="file", mb=11)),
            ("flood", "flood", {}, link, dict(count=4)),
            ("repeat_action", "flood", {}, "This is a long repeated message.", dict(count=4)),
            ("similar_action", "similar", {}, "Please look at my new garden plants", dict(count=3, variations=True)),
        ]
        for key, section, settings, sample, extra in examples:
            for action, result in (("off", "Allow"), ("review", "Review"), ("warn", "Warn in Live"),
                                   ("remove", "Remove in Live"), ("remove_warn", "Remove + Warn in Live"),
                                   ("remove_strike", "Remove + Strike in Live"),
                                   ("remove_block", "Remove + Block in Live · for 5 minutes")):
                with self.subTest(rule=key, action=action):
                    config = {**settings, key:action, section+"_block_for":300}
                    await self.check(config, sample, result, **extra)

    async def test_old_settings_and_invalid_actions(self):
        old = validate({"similar":True, "images":"allow", "files":"allow"})
        self.assertEqual((old["similar_action"], old["images"], old["files"]), ("review","off","off"))
        self.assertEqual(validate({"similar":False})["similar_action"], "off")
        for config in (dict(rate_block_for=-1), dict(media_block_for=0.1), dict(raid_action="kick"),
                       dict(extensions=["zip"], file_action="warn_ban"), dict(flood="enforce")):
            with self.assertRaises(ReviewError):
                validate(config)
        await self.check(dict(allowed=["garden.example"], lure_action="remove_warn"),
                         "Free gift https://garden.example", "Allow")
        await self.check(dict(only=True, allowed=["different.example"], sites_action="warn"),
                         "https://garden.example", "Warn in Live")

    async def test_all_post_rules_compete_across_previous_boundaries(self):
        config = dict(words=["gift"], words_action="review", blocked=["garden.example"],
                      sites_action="warn", limit=2, rate_action="remove", hours=1, new_action="review",
                      raid=2, lure_action="remove_strike", flood="remove_block")
        sample = dict(kind="text", text="Free gift https://garden.example", count=4, new=True)
        result = await simulate(config, sample)
        self.assertEqual(result["action"], "Remove + Block in Live · for 1 hour")
        self.assertEqual([m["rule"] for m in result["matches"]],
                         ["Identical links", "Suspicious links", "Message speed",
                          "Blocked domains", "Blocked words", "New members"])
        await self.check(dict(config, flood="off"), sample["text"], "Remove + Strike in Live", count=4)
        await self.check(dict(words=["garden"], similar_action="remove_warn"),
                         "Visit my community garden this afternoon", "Remove + Warn in Live",
                         count=3, variations=True)

    async def test_exact_and_disguised_phrases_compete_without_reclassifying_literals(self):
        config = dict(words=["offer", "tavros"], words_action="remove", word_disguises="remove_strike")
        result = await simulate(config, dict(kind="text", text="Offer T@vr0$"))
        self.assertEqual(result["action"], "Remove + Strike in Live")
        self.assertEqual([m["rule"] for m in result["matches"]], ["Disguised spelling", "Blocked words"])
        await self.check(config, "Offer tavros", "Remove in Live")
        await self.check(config, "Offer Tаvros", "Remove in Live")  # Cyrillic а is uncertain.

    async def test_longest_block_wins_in_either_order_including_until_lifted(self):
        config = dict(words=["gift"], words_action="remove_block", lure_action="remove_block")
        for first, second, winner, duration in (
                (300, 86400, "Suspicious links", "for 1 day"),
                (604800, 3600, "Blocked words", "for 7 days"),
                (0, 604800, "Blocked words", "until lifted"),
                (86400, 0, "Suspicious links", "until lifted")):
            result = await simulate(dict(config, word_block_for=first, sites_block_for=second),
                                    dict(kind="text", text="Free gift https://garden.example"))
            self.assertEqual(result["action"], "Remove + Block in Live · " + duration)
            self.assertEqual(result["matches"][0]["rule"], winner)


class Connected(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.rook = Rook(self.folder, demo=False)
        self.addAsyncCleanup(self.rook.close)
        self.mod = self.rook.mod
        self.api = self.mod.api = AsyncMock()
        self.rook.mode = "preview"
        self.group = message(1)["chatInfo"]["groupInfo"]
        self.group["membership"].update(groupId=12, groupMemberId=1, memberId="self",
                                        memberProfile={"displayName": "Rook"})
        self.member = dict(message(1)["chatItem"]["chatDir"]["groupMember"],
                           memberId="stable", blockedByAdmin=False, memberStatus="connected")
        self.api.api_list_members.return_value = [self.member]
        self.api.api_list_groups.return_value = [self.group]
        self.api.api_list_contacts.return_value = []
        self.chat = {"chatInfo": {"type":"group", "groupInfo":self.group},"chatItems":[]}
        self.api.api_get_chat.return_value = self.chat
        self.api.api_send_messages.return_value = [message(10)]

        async def block(gid, members, flag):
            self.assertEqual((gid,members), (12,[31]))
            self.member["blockedByAdmin"] = flag
        self.api.api_block_members_for_all.side_effect = block
        await self.rook.refresh()

    def arm(self):
        with patch("moderation.time.time", return_value=time.time()-1):
            self.mod.arm(12)

    async def setup_wait(self, live=True):
        self.group["membership"]["memberRole"] = "admin"
        await self.rook.refresh()
        self.mod.rules.save(12, dict(wait_minutes=10, links_action="warn", hours=24, new_action="remove",
                                     images="remove_strike", escalate=True), 0)
        if live:
            self.arm()
        async def change(gid, mids, role):
            self.assertEqual((gid, mids), (12, [31]))
            self.member.update(memberRole=role, updatedAt="changed-" + role)
        self.api.api_set_members_role.side_effect = change
        self.join = dict(type="joinedGroupMember", groupInfo=self.group, member=self.member.copy())
        await self.rook.event(self.join)

    async def test_posting_wait_expiry_and_normal_rules(self):
        await self.setup_wait()
        config, _ = self.mod.rules.get(12)
        self.assertEqual((config["hours"],config["new_action"]), (0,"off"))
        sample = await simulate(config, dict(new=True, kind="image", text="https://example.com"))
        self.assertEqual(sample["action"], "Read-only")
        self.assertIn("10 minutes", sample["reason"])
        row = self.rook.waits.find(12,31)
        self.assertEqual(row["deadline"]-row["joined"],600)
        self.assertEqual(row["status"], "observer")
        await self.rook.event(self.join)
        self.api.api_set_members_role.assert_awaited_once_with(12, [31], "observer")
        await self.matched_post(21, "https://example.com")
        await self.matched_post(22, "Caption", media="image", name="pic.jpg")
        await self.matched_post(23, "Hello")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)
        self.api.api_send_messages.assert_not_awaited()
        self.assertIsNone(self.rook.members.find(12,31))
        from posting_wait import PostingWait
        timers = PostingWait(self.rook)
        with patch("posting_wait.time.time",return_value=row["deadline"]-1):
            await timers.tick()
        self.assertEqual(self.member["memberRole"],"observer")
        with patch("posting_wait.time.time",return_value=row["deadline"]):
            await timers.tick()
        self.assertEqual(self.member["memberRole"],"member")
        self.assertFalse(timers.state())
        await self.matched_post(24, "https://example.com")
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)

    async def test_posting_wait_early_release(self):
        await self.setup_wait()
        wait, = self.rook.waits.state()
        data = dict(wait, op="allowPosting", id=12, confirm=True)
        for changed in (dict(identity="another"), dict(deadline=0), dict(confirm=False),dict(id=13)):
            with self.assertRaises(ReviewError):
                await self.rook.action(dict(data, **changed))
        await self.rook.action(data)
        await self.rook.event(self.join)
        self.assertEqual(self.api.api_set_members_role.await_count, 2)
        self.assertEqual(self.member["memberRole"], "member")
        self.assertFalse(self.rook.waits.state())

    async def test_posting_wait_leaves_existing_observers_and_staff_alone(self):
        self.member["memberRole"]="observer"
        await self.setup_wait()
        for i,role in enumerate(("moderator","admin","owner","author","member"), 32):
            self.member.update(groupMemberId=i, memberRole=role, blockedByAdmin=role=="member")
            await self.rook.event(dict(self.join,member=self.member.copy()))
        self.api.api_set_members_role.assert_not_awaited()
        self.assertFalse(self.rook.waits.state())

    async def test_posting_wait_requires_live_and_fresh_join(self):
        now = time.time()
        with patch("moderation.time.time", return_value=now):
            await self.setup_wait(live=False)
            self.mod.arm(12)
        with patch("moderation.time.time", return_value=now + 1):
            await self.rook.event(self.join)
        self.api.api_set_members_role.assert_not_awaited()
        self.assertFalse(self.rook.waits.state())

    async def test_posting_wait_first_seen_after_arm_in_same_tick(self):
        now = time.time()
        with patch("moderation.time.time", return_value=now):
            self.mod.arm(12)
            await self.setup_wait(live=False)
            await self.rook.event(self.join)
        self.api.api_set_members_role.assert_awaited_once_with(12, [31], "observer")
        wait, = self.rook.waits.state()
        self.assertEqual(wait["deadline"], now + 600)
        with patch("posting_wait.time.time", return_value=now + 601):
            await self.rook.waits.tick()
        self.assertEqual(self.member["memberRole"], "member")
        self.assertFalse(self.rook.waits.state())

    async def test_posting_wait_respects_later_role_changes(self):
        await self.setup_wait()
        await self.rook.event(dict(type="memberRole", groupInfo=self.group, byMember={"groupMemberId":2},
                                   member=self.member.copy()))
        self.assertFalse(self.rook.waits.state())
        self.api.api_set_members_role.assert_awaited_once_with(12, [31], "observer")

    async def test_posting_wait_never_promotes_unverified_observer(self):
        await self.setup_wait()
        self.member["updatedAt"]="later-admin-edit"
        row, = self.rook.waits.state()
        with patch("posting_wait.time.time",return_value=row["deadline"]):
            await self.rook.waits.tick()
        self.assertEqual(self.rook.waits.find(12,31)["status"],"check")
        self.api.api_set_members_role.assert_awaited_once_with(12, [31], "observer")

    async def test_posting_wait_does_not_promote_replaced_members_or_lift_bans(self):
        await self.setup_wait()
        row, = self.rook.waits.state()
        self.mod.disarm(12)
        with patch("posting_wait.time.time",return_value=row["deadline"]):
            await self.rook.waits.tick()
            self.assertTrue(self.rook.waits.state())
            self.mod.arm(12)
            self.member["blockedByAdmin"] = True
            await self.rook.waits.tick()
        self.assertTrue(self.rook.waits.state())
        self.member.update(memberId="replaced", blockedByAdmin=False)
        with patch("posting_wait.time.time",return_value=row["deadline"]+31):
            await self.rook.waits.tick()
        self.assertFalse(self.rook.waits.state())
        self.api.api_set_members_role.assert_awaited_once_with(12, [31], "observer")

    async def test_posting_wait_tracks_accepted_member_through_connection(self):
        self.member.update(memberStatus="accepted")
        await self.setup_wait()
        row, = self.rook.waits.state()
        self.member.update(memberStatus="connected", updatedAt="connected")
        await self.rook.event(dict(type="connectedToGroupMember", member=self.member.copy(), groupInfo=self.group))
        with patch("posting_wait.time.time",return_value=row["deadline"]):
            await self.rook.waits.tick()
        self.assertEqual(self.member["memberRole"],"member")
        await self.rook.event(dict(type="connectedToGroupMember", member=self.member.copy(), groupInfo=self.group))
        self.assertFalse(self.rook.waits.state())

    async def test_posting_wait_filter_only_if_simplex_role_change_fails(self):
        await self.setup_wait(live=False)
        self.member["groupMemberId"]=32
        self.arm()
        self.api.api_set_members_role.side_effect=RuntimeError("unavailable")
        await self.rook.event(dict(self.join, member=self.member.copy()))
        row, = self.rook.waits.state()
        self.assertEqual(row["status"],"filter")
        await self.matched_post(21,"https://example.com")
        self.api.api_delete_member_chat_item.assert_awaited_once()
        self.api.api_send_messages.assert_not_awaited()
        with patch("posting_wait.time.time",return_value=row["deadline"]):
            await self.rook.waits.tick()
        self.assertFalse(self.rook.waits.state())
        self.api.api_set_members_role.assert_awaited_once_with(12, [32], "observer")

    async def test_legacy_switch_and_group_policy_reload(self):
        db = self.mod.inbox.db
        db.execute("""INSERT INTO policies VALUES (12,'{"lookalikes":false}',3)""")
        rules = Rules(db)
        c, revision = rules.get(12)
        self.assertEqual(c["links_action"], "off")
        self.assertEqual((c["name_disguises"], c["word_disguises"], revision), ("off", "review", 3))
        self.assertNotIn("lookalikes", c)
        rules.save(12, dict(c, word_disguises="enforce"), revision)
        self.assertEqual(Rules(db).get(12)[0]["word_disguises"], "review")
        db.execute("""INSERT INTO policies VALUES (14,'{"name_action":"warn","name_disguises":"enforce",
                        "words_action":"remove","word_disguises":"enforce"}',5)""")
        migrated, version = Rules(db).get(14)
        self.assertEqual((migrated["name_disguises"], migrated["word_disguises"], version), ("warn", "remove", 5))
        self.assertEqual(Rules(db).get(13)[0]["name_disguises"], "review")

    async def test_disguised_caption_trust_and_filename_priority(self):
        rules = self.mod.rules
        rules.save(12, dict(words=["tavros"], words_action="remove"), 0)
        item = message(1, "T@vr0$")["chatItem"]
        item["content"]["msgContent"]["type"] = "image"
        item["file"] = dict(fileName="ordinary.jpg")
        hits, _ = rules.check(12, 31, item, 0, 0)
        self.assertEqual((hits[0].kind, hits[0].action), ("disguised", "review"))
        self.assertIn("tavros", hits[0].reason)
        self.assertFalse(rules.check(12, 31, item, 0, 0, skips={"words"})[0])
        self.assertFalse(rules.check(22, 31, item, 0, 0)[0])
        item["file"]["fileName"] = "Tavros.jpg"
        self.assertEqual(rules.check(12, 31, item, 0, 0)[0][0].action, "remove")

    async def matched_post(self, number, text, *, media=None, name="", age=0):
        entry = message(number, text, age=age)
        item = entry["chatItem"]
        item["chatDir"]["groupMember"] = self.member.copy()
        if media:
            item["content"]["msgContent"]["type"] = media
            item["file"] = dict(fileName=name, fileId=number, fileSize=100)
        self.chat["chatItems"].append(item)
        async def remove(gid, ids):
            originals = {i["meta"]["itemId"]:i for i in self.chat["chatItems"]}
            return [dict(deletedChatItem=dict(chatInfo=self.chat["chatInfo"], chatItem=originals[i])) for i in ids]
        self.api.api_delete_member_chat_item.side_effect = remove
        await self.mod.ingest(entry)

    async def test_all_links_detects_simplex_targets_and_stays_in_preview(self):
        self.mod.rules.save(12, dict(links_action="remove_block", allowed=["trusted.example"]), 0)
        items = [
            {"type":"chat", "chatLink":{"type":"invitation", "invLink":"simplex:/invitation#link"}},
            {"type":"link", "preview":{"uri":"https://other.example"}},
            {"type":"image", "text":"Caption example.com"},
            {"type":"text", "text":"Read this"},
            {"type":"text", "text":"trusted.example"},
            {"type":"text", "text":"A marked link"},
        ]
        for i, content in enumerate(items, 1):
            entry = message(i, "Details")
            item = entry["chatItem"]
            item["content"]["msgContent"].update(content)
            if i == 4:
                item["meta"]["hasLink"] = True
            if i == 5:
                item["formattedText"] = [{"format":{"type":"hyperLink","linkUri":"https://outside.example"}}]
            if i == 6:
                item["formattedText"] = [{"format":{"type":"uri"}, "text":"https://outside.example"}]
            await self.mod.ingest(entry)
        self.assertEqual(len(self.mod.inbox.list()), len(items))
        for case in self.mod.inbox.list():
            self.assertEqual((case["kind"],case["matches"][0]["rule"]),("links","All links"))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        self.assertEqual(self.mod.rules.get(13)[0]["links_action"], "off")

    async def test_all_links_overlaps_and_member_exceptions(self):
        self.mod.rules.save(12, dict(links_action="warn", lure_action="remove_warn",
                                     blocked=["garden.example"], sites_action="remove"), 0)
        self.arm()
        await self.matched_post(1, "Free gift https://garden.example")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1])
        self.api.api_send_messages.assert_awaited_once()
        case, = self.mod.inbox.list()
        self.assertEqual([m["rule"] for m in case["matches"]],
                         ["Suspicious links", "Blocked domains", "All links"])
        user, = await self.rook.members.roster(12)
        await self.rook.members.file(12, dict(op="memberSave", mid=31, identity=user["identity"],
                                              skips=["links"], revision=0, confirm=True))
        await self.matched_post(2, "https://other.example")
        await self.matched_post(3, "https://garden.example")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 2)
        self.api.api_delete_member_chat_item.assert_awaited_with(12, [3])
        self.api.api_send_messages.assert_awaited_once()

    async def test_identical_messages_in_a_longer_window_only_use_fresh_arrivals(self):
        self.mod.rules.save(12,dict(repeat_count=3,repeat_seconds=90,flood="remove_strike"),0)
        self.arm()
        start=time.time()
        for i,offset in enumerate((0,40,80),1):
            with patch("moderation.time.time",return_value=start+offset):
                self.mod.prune()
                await self.matched_post(i,"https://garden.example")
                if i<3:
                    self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[1,2,3])
        self.assertEqual(self.rook.members.stats()[0]["strikes"],1)
        with patch("moderation.time.time",return_value=start+160):
            for i in (4,5):
                await self.matched_post(i,"https://other.example",age=45)
            await self.matched_post(6,"https://other.example")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,1)

    async def test_custom_repeat_and_similar_windows_expire_independently(self):
        self.mod.rules.save(12,dict(repeat_count=2,repeat_seconds=5,similar_count=2,similar_seconds=75,
                                    similar_action="review"),0)
        now=time.time()
        text="Come visit our garden with your family this weekend"
        await self.matched_post(1,text)
        with patch("moderation.time.time",return_value=now+6):
            await self.matched_post(2,text)
            self.assertFalse(self.mod.inbox.list())
        with patch("moderation.time.time",return_value=now+71):
            self.mod.prune()
            await self.matched_post(3,text+" please")
        with patch("moderation.time.time",return_value=now+150):
            await self.matched_post(4,text+" today")
        case,=self.mod.inbox.list()
        self.assertEqual((case["kind"],case["copies"]),("similar",1))
        self.assertIn("75s",case["reason"])

    async def test_repeated_text_strikes_once_per_burst(self):
        self.mod.rules.save(12, dict(repeat_action="remove_strike", escalate=True), 0)
        self.arm()
        for i in range(1, 11):
            await self.matched_post(i, "The same repeated text from this user.")
        batches = [c.args[1] for c in self.api.api_delete_member_chat_item.await_args_list]
        self.assertEqual(batches, [[1,2,3,4], [5], [6], [7], [8], [9], [10]])
        card, = self.rook.state()["cases"]
        self.assertEqual(card["burst"]["removed"], 10)
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 1)
        self.api.api_send_messages.assert_not_awaited()

    async def test_repeated_link_consolidates_prior_review(self):
        self.mod.rules.save(12, dict(flood="remove_warn", lure_action="review"), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "Free gift https://garden.example")
        case, = self.mod.inbox.list()
        self.assertEqual((case["kind"], case["status"], case["copies"]), ("flood", "automatic", 4))
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1, 2, 3, 4])
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("repeatedly", str(self.api.api_send_messages.await_args))

    async def test_repeat_wins_and_merges_reviews_without_double_strikes(self):
        self.mod.rules.save(12, dict(words=["garden"], words_action="review", limit=2,
                                     rate_action="review", flood="remove_strike", escalate=True), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "Visit the garden https://garden.example")
        case, = self.mod.inbox.list()
        self.assertEqual((case["status"], case["copies"]), ("automatic", 4))
        self.assertEqual([m["rule"] for m in case["matches"]], ["Identical links", "Blocked words", "Message speed"])
        await self.mod.ingest(dict(chatInfo=self.chat["chatInfo"], chatItem=self.chat["chatItems"][-1]))
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1, 2, 3, 4])
        stats, = self.rook.members.stats()
        self.assertEqual((stats["strikes"], stats["warnings"], stats["steps"]), (1, 0, 0))
        self.api.api_send_messages.assert_not_awaited()

    async def test_stronger_single_post_rule_never_punishes_earlier_copies(self):
        self.mod.rules.save(12, dict(limit=3, rate_action="remove_strike", flood="remove_warn"), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "https://garden.example")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [4])
        case, = self.mod.inbox.list()
        self.assertEqual([m["rule"] for m in case["matches"]], ["Message speed", "Identical links"])
        self.api.api_send_messages.assert_not_awaited()

    async def test_longer_block_is_applied_once_and_history_survives_edits(self):
        self.mod.rules.save(12, dict(words=["gift"], words_action="remove_block", word_block_for=300,
                                     lure_action="remove_block", sites_block_for=86400, escalate=True), 0)
        self.arm()
        await self.matched_post(1, "Free gift https://garden.example")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1])
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        stats, = self.rook.members.stats()
        self.assertAlmostEqual(stats["until"] - time.time(), 86400, delta=5)
        self.assertEqual((stats["steps"], stats["strikes"], stats["warnings"]), (0, 0, 0))
        self.mod.rules.save(12, {}, 1)
        case, = self.rook.state()["cases"]
        event, = self.rook.members.history()
        self.assertEqual((event["case_id"], event["action"]), (case["id"], "ban"))
        self.assertEqual([(m["rule"], m["action"]) for m in case["matches"]],
                         [("Suspicious links", "Remove + Block · 1 day"), ("Blocked words", "Remove + Block · 5 minutes")])

    async def test_warning_only_shows_matches_once_in_activity(self):
        self.mod.rules.save(12, dict(words=["gift"], words_action="review", lure_action="warn"), 0)
        self.arm()
        await self.matched_post(1, "Free gift https://garden.example")
        self.assertFalse(self.mod.inbox.list())
        event, = self.rook.members.history()
        self.assertEqual([m["rule"] for m in event["matches"]], ["Suspicious links", "Blocked words"])
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_overlapping_media_actions_use_one_consequence_and_correct_timer(self):
        self.mod.rules.save(12, dict(files="remove_warn", extensions=["exe"], file_action="remove_block",
                                     media_block_for=86400, limit=1, rate_action="remove_strike",
                                     rate_block_for=300, escalate=True), 0)
        self.arm()
        await self.matched_post(1, "hello")
        await self.matched_post(2, "", media="file", name="tool.exe")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [2])
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        stats, = self.rook.members.stats()
        self.assertAlmostEqual(stats["until"] - time.time(), 86400, delta=5)
        self.assertEqual((stats["steps"], stats["strikes"], stats["warnings"]), (0, 0, 0))
        self.api.api_send_messages.assert_not_awaited()

    async def test_rate_warning_and_role_specific_exemptions(self):
        self.mod.rules.save(12, dict(limit=1, rate_action="warn", sites_action="remove_block",
                                     blocked=["garden.example"]), 0)
        user, = await self.rook.members.roster(12)
        await self.rook.members.file(12, dict(op="memberSave", mid=31, identity=user["identity"],
                                             skips=["sites"], revision=0))
        self.arm()
        await self.matched_post(1, "https://garden.example")
        await self.matched_post(2, "second")
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("message limit", str(self.api.api_send_messages.await_args))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_disabled_raid_does_not_start_or_leave_a_surge(self):
        now = time.time()
        self.mod.rules.save(12, dict(raid=2), 0)
        self.assertFalse(self.mod.rules.joined(12, 22, now, now))
        self.assertTrue(self.mod.rules.joined(12, 23, now, now))
        self.mod.rules.save(12, dict(raid=2, raid_action="off"), 1)
        for mid in (31, 32):
            self.mod.rules.joined(12, mid, now, now)
        self.assertNotIn(12, self.mod.rules.joins)
        self.assertEqual(self.mod.rules.get(12)[0]["raid"],0)
        await self.matched_post(1, "https://garden.example")
        self.assertFalse(self.mod.inbox.list())

    async def raid_setup(self, existing=False):
        self.group["membership"]["memberRole"]="owner"
        profile=dict(displayName="Garden",fullName="",description="Before")
        if existing:
            profile["memberAdmission"]={"review":"all"}
        self.group.update(groupProfile=profile,fullGroupPreferences={})
        self.api.api_list_contacts.return_value=[dict(contactId=7,localDisplayName="Mod")]
        self.mod.recipient=7
        await self.rook.refresh()
        self.mod.rules.save(12,dict(raid=2,raid_seconds=10,raid_approval=True,raid_wait=30,wait_minutes=10),0)
        async def update(gid,profile):
            self.assertEqual(gid,12)
            self.group["groupProfile"]=profile
            return self.group
        self.api.api_update_group_profile.side_effect=update
        self.start_raid=dict(op="raidStart",id=12,revision=1,confirm=True)
        self.arm()

    async def test_raid_extend_restore_and_recover_on_restart(self):
        await self.raid_setup()
        roster=[self.member,dict(self.member,groupMemberId=32,memberId="other")]
        self.api.api_list_members.return_value=roster
        async def change(gid,mids,role):
            next(m for m in roster if m["groupMemberId"] in mids)["memberRole"]=role
        self.api.api_set_members_role.side_effect=change
        for member in roster:
            await self.rook.event(dict(type="joinedGroupMember",groupInfo=self.group,member=member.copy()))
        row=self.rook.raids.get(12)
        self.assertEqual(row["admission"],"temporary")
        self.assertEqual(self.group["groupProfile"]["memberAdmission"],dict(review="all"))
        self.api.api_send_text_message.assert_awaited_once()
        for mid in (31,32):
            hold=self.rook.waits.find(12,mid)
            self.assertEqual(hold["deadline"]-hold["joined"],1800)
            self.assertEqual(hold["normal_deadline"]-hold["joined"],600)
        self.group["groupProfile"]["description"]="Changed during protection"
        from raid_protection import RaidProtection
        timers=RaidProtection(self.rook)
        self.mod.next_alert=0
        with patch("raid_protection.time.time",return_value=row["until"]+1):
            await timers.tick()
            await self.rook.waits.tick()
        self.assertFalse(self.rook.waits.state())
        self.assertFalse(timers.get(12))
        self.assertNotIn("memberAdmission",self.group["groupProfile"])
        self.assertEqual(self.group["groupProfile"]["description"],"Changed during protection")
        self.assertEqual(self.api.api_send_text_message.await_count,2)
        self.assertEqual(self.mod.rules.get(12)[0]["wait_minutes"],10)

    async def test_manual_raid_never_undo_existing_or_manual_approval(self):
        await self.raid_setup(existing=True)
        await self.rook.action(self.start_raid)
        row=self.rook.raids.get(12)
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(self.start_raid,op="raidEnd",started=0))
        await self.rook.action(dict(self.start_raid,op="raidEnd",started=row["started"]))
        self.api.api_update_group_profile.assert_not_awaited()
        self.group["groupProfile"].pop("memberAdmission")
        await self.rook.action(self.start_raid)
        before=dict(self.group,groupProfile={"displayName":"Garden"})
        self.rook.raids.group_updated(dict(fromGroup=before,toGroup=self.group,member_={"groupMemberId":44}))
        await self.rook.raids.end(12)
        self.api.api_update_group_profile.assert_awaited_once()
        self.assertIn("memberAdmission", self.group["groupProfile"])

    async def test_end_raid_early_keeps_normal_wait_and_respects_alert_toggle(self):
        await self.raid_setup()
        config,revision=self.mod.rules.get(12)
        self.mod.rules.save(12,dict(config,raid=0,raid_alerts=False,raid_approval=False),revision)
        await self.rook.action(dict(self.start_raid,revision=2))
        async def change(gid,mids,role):
            self.member["memberRole"]=role
        self.api.api_set_members_role.side_effect=change
        await self.rook.event(dict(type="joinedGroupMember",groupInfo=self.group,member=self.member.copy()))
        row=self.rook.waits.find(12,31)
        self.assertEqual(row["deadline"]-row["joined"],1800)
        await self.rook.raids.end(12)
        short=self.rook.waits.find(12,31)
        self.assertEqual(short["deadline"]-short["joined"],600)
        self.assertEqual(self.member["memberRole"],"observer")
        self.api.api_update_group_profile.assert_not_awaited()
        self.api.api_send_text_message.assert_not_awaited()

    async def test_raid_ignores_old_joins_and_does_not_extend_itself(self):
        await self.raid_setup()
        start=time.time()
        for mid,offset in ((91,0),(92,11),(92,12)):
            await self.mod.joined(self.group,mid,start+offset,start+offset)
        self.assertIsNone(self.rook.raids.get(12))
        await self.mod.joined(self.group,93,start+13,start+13)
        row=self.rook.raids.get(12)
        self.assertEqual(row["until"]-row["started"],1800)
        for mid in (94,95,96):
            await self.mod.joined(self.group,mid,start+14,start+14)
        self.assertEqual(row["until"],self.rook.raids.get(12)["until"])
        self.api.api_update_group_profile.assert_awaited_once()

    async def test_raid_migration_does_not_grant_extra_permissions(self):
        previous=validate(dict(raid=8,raid_action="remove",raid_block_for=300))
        self.assertNotIn("raid_action",previous)
        self.assertEqual(previous["raid"],8)
        self.assertFalse(previous["raid_approval"] or previous["raid_wait"] or previous["coordinated"])
        for bad in (dict(raid_seconds=0),dict(raid_minutes=1441),dict(raid_wait=-1),dict(raid_approval=1)):
            with self.assertRaises(ReviewError):
                validate(bad)

    async def test_raid_preview_role_confirmation_and_retries(self):
        await self.raid_setup()
        self.mod.disarm(12)
        for mid in (31,32):
            await self.mod.joined(self.group,mid,time.time())
        with self.assertRaises(ReviewError):
            await self.rook.action(self.start_raid)
        self.arm()
        for bad in (dict(revision=0),dict(confirm=False)):
            with self.assertRaises(ReviewError):
                await self.rook.action(dict(self.start_raid,**bad))
        self.group["membership"]["memberRole"]="admin"
        with self.assertRaises(ReviewError):
            await self.rook.action(self.start_raid)
        self.api.api_update_group_profile.assert_not_awaited()
        self.group["membership"]["memberRole"]="owner"
        await self.rook.action(self.start_raid)
        change=self.api.api_update_group_profile.side_effect
        self.api.api_update_group_profile.side_effect=TimeoutError()
        with self.assertRaises(ReviewError):
            await self.rook.raids.end(12)
        row=self.rook.raids.get(12)
        self.api.api_update_group_profile.side_effect=change
        with patch("raid_protection.time.time",return_value=row["retry"]+1):
            await self.rook.raids.tick()
        self.assertNotIn("memberAdmission",self.group["groupProfile"])

    async def test_coordinated_spam_needs_distinct_members_and_only_reviews(self):
        config=dict(coordinated=True,raid=0,allowed=["good.example"])
        self.mod.rules.save(12,config,0)
        self.arm()
        text="Visit the new community gardens on Sunday"
        for i,mid in enumerate([31,31,32,33,34],1):
            await self.mod.ingest(message(i,text+str(i),mid=mid))
            if i<4:
                self.assertFalse(self.mod.inbox.list())
        case,=self.mod.inbox.list()
        self.assertEqual((case["kind"],case["status"],case["copies"]),("coordinated","pending",1))
        for mid in (34,35,36):
            await self.mod.ingest(message(mid,"https://good.example",mid=mid))
        self.assertEqual(len(self.mod.inbox.list()),1)
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_set_members_role.assert_not_awaited()
        sample=await simulate(dict(config,links_action="warn"),dict(kind="text",text="https://other.example",count=3,different=True))
        self.assertEqual([m["rule"] for m in sample["matches"]],["All links","Coordinated spam"])

    async def test_similar_action_only_targets_newest_and_stale_posts_do_not_act(self):
        self.mod.rules.save(12, dict(similar_action="remove_warn", blocked=["garden.example"],
                                     sites_action="remove_strike"), 0)
        self.arm()
        await self.matched_post(1, "https://garden.example", age=90)
        for i in (2, 3, 4):
            await self.matched_post(i, f"The garden is open every day at {i}.")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [4])
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("small changes", str(self.api.api_send_messages.await_args))
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 0)

    async def word_event(self, number, action, *, confirmed=True, live=True, spelling="T@vr0$"):
        config = dict(words=["tavros"], words_action="off", word_disguises=action,
                      word_block_for=300, escalate=True)
        self.mod.rules.save(12, config, self.mod.rules.get(12)[1])
        if live:
            self.arm()
        entry = message(number, spelling)
        entry["chatItem"]["chatDir"]["groupMember"] = self.member.copy()
        self.chat["chatItems"] = [entry["chatItem"]]
        self.api.api_delete_member_chat_item.return_value = [dict(deletedChatItem=entry)] if confirmed else []
        await self.mod.ingest(entry)
        await self.mod.ingest(entry)
        return entry

    async def test_warn_only_and_combined_word_actions_do_not_double_escalate(self):
        await self.word_event(21, "warn")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()
        await self.word_event(22, "remove_warn")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [22])
        await self.word_event(23, "remove_strike")
        await self.word_event(24, "remove_block")
        stats, = self.rook.members.stats()
        self.assertEqual((stats["warnings"], stats["strikes"], stats["steps"]), (1, 0, 0))
        self.assertAlmostEqual(stats["until"] - time.time(), 300, delta=5)
        self.assertFalse(stats["renameBlock"])
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        card, = self.rook.state()["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (4, 3))
        self.assertEqual([e["action"] for e in card["burst"]["effects"]], ["warn", "ban"])

    async def test_ten_posts_one_strike_then_new_window_at_thirty_seconds(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike", escalate=True), 0)
        self.arm()
        start = time.time()
        for i in range(10):
            with patch("time.time", return_value=start+i*0.25):
                await self.matched_post(i+1, f"Spam {i}")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 10)
        self.assertEqual(len(self.mod.inbox.list()), 10)
        state = self.rook.state()
        card, = state["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (10, 10))
        self.assertEqual([e["action"] for e in card["burst"]["effects"]], ["strike"])
        self.assertEqual(state["events"], [])
        with patch("time.time", return_value=start+29.99):
            await self.matched_post(11, "spam near boundary")
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 1)
        with patch("time.time", return_value=start+30):
            await self.matched_post(12, "spam at boundary")
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 2)
        self.assertEqual(len(self.rook.state()["cases"]), 2)
        self.api.api_send_messages.assert_not_awaited()

    async def test_warning_only_burst_and_manual_warning_are_independent(self):
        from members import identity, mention
        self.mod.rules.save(12, dict(words=["spam"], words_action="warn"), 0)
        self.arm()
        for i in range(10):
            await self.matched_post(i+1, f"Spam {i}")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()
        card, = self.rook.state()["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (10, 0))
        await self.rook.members.act(12, dict(action="warn", mid=31, confirm=True, revision=1,
            identity=identity(self.member), mention=mention(self.member), reason="Moderator reminder"))
        self.assertEqual(self.api.api_send_messages.await_count, 2)
        manual, = self.rook.state()["events"]
        self.assertIsNone(manual["case_id"])

    async def test_shared_guard_does_not_promote_a_suppressed_escalation_warning(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike",
                                     limit=1, rate_action="remove", escalate=True), 0)
        self.arm()
        await self.matched_post(1, "spam")
        await self.matched_post(2, "too soon")
        self.api.api_delete_member_chat_item.assert_awaited_with(12, [2])
        self.api.api_send_messages.assert_not_awaited()
        self.assertEqual(self.rook.members.stats()[0]["steps"], 0)
        with patch("time.time", return_value=time.time()+31):
            await self.matched_post(3, "start again")
            await self.matched_post(4, "over limit")
            await self.matched_post(5, "spam again")
        self.api.api_send_messages.assert_awaited_once()
        stats, = self.rook.members.stats()
        self.assertEqual((stats["strikes"],stats["steps"]), (1, 1))
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_step_policy_migration_bounds_and_sources(self):
        old=validate(dict(escalate=True,ban_for=86400,kick=True,expire_days=9))
        self.assertEqual(old["escalation_mode"],"shared")
        self.assertEqual(old["escalation_custom"],{})
        self.assertEqual(old["escalation_steps"],["warn","ban_86400","kick"])
        self.assertEqual((old["offense_days"],old["expire_days"],old["offense_seconds"]),(9,9,30))
        self.assertEqual(validate(old),old)
        for bad in (dict(escalation_steps=["kick","strike","kick"]),
                    dict(escalation_mode="all"), dict(escalation_mode=True),
                    dict(escalation_custom={"wait":["warn","strike","repeat"]}),
                    dict(escalation_custom={"links":["warn","kick","repeat"]}),
                    dict(escalation_custom={"rate":["warn","strike","ban_0"]}),
                    dict(escalation_custom={"words":"abc"}),dict(escalation_custom=[]),
                    dict(escalation_steps=["repeat","warn","strike"]),
                    dict(escalation_steps=["warn","ban_0","repeat"]),
                    dict(escalation_steps=["warn"]),dict(escalation_skip=["wait"]),
                    dict(escalation_warn=["wait"]),dict(escalation_warn=["name_action"]),
                    dict(offense_seconds=29),dict(offense_days=366),dict(offense_seconds=True)):
            with self.assertRaises(ReviewError):
                validate(bad)
        self.mod.rules.save(12,dict(images="remove",files="remove",escalation_skip=["images"],
            escalate=True,escalation_steps=["strike","warn","repeat"]),0)
        self.arm()
        await self.matched_post(1,"",media="image",name="pic.jpg")
        self.assertFalse(self.rook.members.stats())
        await self.matched_post(2,"",media="file",name="doc.pdf")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,2)
        self.assertEqual(self.rook.members.stats()[0]["strikes"],1)
        self.assertEqual(self.rook.members.stats()[0]["steps"],1)
        self.api.api_send_messages.assert_not_awaited()

    async def test_mixed_rule_simulator_and_shared_speed_block(self):
        self.mod.rules.save(12, dict(links_action="warn", escalation_warn=["links"], escalate=True,
                                     limit=2, seconds=5, rate_action="remove"), 0)
        self.arm()
        req = dict(op="testEscalation", id=12, revision=1, source="links", other="rate", scenario="mixed", draft={})
        self.assertEqual((await self.rook.action(req))["effects"], ["warn","ban_3600"])
        separate = {"escalation_mode":"per_rule"}
        self.assertEqual((await self.rook.action(dict(req,draft=separate)))["effects"], ["warn","warn"])
        for invalid in (dict(req, other="links"),dict(req, other="wait"),dict(req,draft={"escalation_skip":["rate"]})):
            with self.assertRaises(ReviewError):
                await self.rook.action(invalid)
        self.assertFalse(self.rook.members.stats())
        self.assertEqual(self.mod.rules.get(12)[0]["escalation_mode"],"shared")
        now=time.time()
        for i,offset in enumerate((0,58,59,60),1):
            with patch("time.time",return_value=now+offset):
                await self.matched_post(i,"https://garden.example" if i==1 else f"Post {i}")
        row,=self.rook.members.stats()
        self.assertEqual((row["steps"],row["ruleSteps"],row["until"]),(2,{"links":1,"rate":1},now+3660))
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[4])

    async def test_custom_link_and_speed_penalties_keep_one_winner_and_cooldown(self):
        custom={"links":["warn","ban_3600","ban_86400"],"rate":["warn","warn","ban_300"]}
        self.mod.rules.save(12,dict(links_action="warn",escalation_warn=["links"],escalate=True,
            escalation_mode="per_rule",escalation_custom=custom,escalation_steps=["strike","strike","repeat"],
            limit=2,seconds=5,rate_action="remove",offense_days=1),0)
        self.arm()
        now=time.time()
        async def send(i,offset,text):
            with patch("time.time",return_value=now+offset):
                await self.rook.members.expire()
                await self.matched_post(i,text)
            return self.rook.members.stats()[0]
        await send(1,0,"https://garden.example/start")
        for i,offset in enumerate((10,40,80,120),1):
            await send(3*i,offset-2,"a")
            await send(3*i+1,offset-1,"b")
            row=await send(3*i+2,offset,f"https://garden.example/{i}")
            self.assertEqual(row["ruleSteps"].get("links"),1)
            self.assertEqual(row["ruleSteps"].get("rate",0),i-1)
            self.assertEqual(row["until"],now+420 if offset==120 else None)
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,4)
        self.assertEqual(self.api.api_send_messages.await_count,3)
        row=await send(20,421,"https://garden.example/next")
        self.assertEqual(row["until"],now+421+3600)
        row=await send(21,4022,"https://garden.example/again")
        self.assertEqual(row["until"],now+4022+86400)
        self.assertEqual((row["ruleSteps"],row["warnings"],row["strikes"]),({"rate":3,"links":3},3,0))
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,4)
        self.rook.reset_inbox()
        self.assertEqual(self.rook.mod.rules.get(12)[0]["escalation_custom"],custom)

    async def test_custom_drafts_fallback_repeat_and_shared_mode(self):
        custom={"images":["strike","ban_300","repeat"],"files":["warn","warn","ban_86400"]}
        self.mod.rules.save(12,dict(escalate=True,images="remove",files="remove",links_action="warn",
                                     escalation_warn=["links"],escalation_mode="per_rule"),0)
        self.arm()
        async def preview(source,scenario="separate",**draft):
            result=await self.rook.action(dict(op="testEscalation",id=12,revision=1,source=source,
                scenario=scenario,other="files",draft={"escalation_custom":custom,**draft}))
            return result["effects"]
        self.assertEqual(await preview("images"),["strike","ban_300","ban_300"])
        self.assertEqual(await preview("images","mixed"),["strike","warn"])
        self.assertEqual(await preview("images","mixed",escalation_mode="shared"),["warn","ban_3600"])
        self.assertEqual(await preview("images","burst"),["strike"])
        self.assertEqual(await preview("images","daily",offense_days=1),["strike"]*3)
        self.assertEqual(await preview("files"),custom["files"])
        self.assertEqual(await preview("links"),["warn","ban_3600","ban_3600"])
        self.assertEqual(await preview("files",escalation_skip=["files"]),[])
        self.assertEqual(self.mod.rules.get(12)[0]["escalation_custom"],{})
        self.assertFalse(self.rook.members.stats())
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_only_active_custom_member_removal_requires_admin(self):
        c=dict(escalate=True,links_action="warn",escalation_warn=["links"],escalation_mode="per_rule",
               escalation_custom={"links":["warn","strike","kick"]})
        self.mod.rules.save(12,c,0)
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(op="enable",id=12,revision=1,confirm=True))
        self.assertNotIn(12,self.mod.live)
        self.mod.rules.save(12,dict(c,escalation_mode="shared"),1)
        await self.rook.action(dict(op="enable",id=12,revision=2,confirm=True))
        self.assertIn(12,self.mod.live)
        await self.rook.action(dict(op="rules",id=12,revision=2,confirm=True,config=dict(c,escalation_warn=[])))
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(op="rules",id=12,revision=3,confirm=True,config=c))
        self.assertEqual(self.mod.rules.get(12)[0]["escalation_warn"],[])
        self.api.api_remove_members.assert_not_awaited()

    async def test_per_rule_keeps_global_cooldown_but_advances_independently(self):
        c=dict(links_action="warn",escalation_warn=["links"],escalate=True,escalation_mode="per_rule",
               limit=2,seconds=5,rate_action="remove",offense_seconds=60,offense_days=1)
        self.mod.rules.save(12,c,0)
        self.arm()
        now=time.time()
        for i,offset in enumerate((0,38,39,40,58,59,60,120),1):
            with patch("time.time",return_value=now+offset):
                await self.matched_post(i,f"https://garden.example/{i}" if i in (1,8) else f"Post {i}")
                row,=self.rook.members.stats()
                if offset==40:  # The warning throttle has expired. The longer cooldown still applies.
                    self.assertEqual(row["ruleSteps"],{"links":1})
                if offset==60:
                    self.assertEqual((row["ruleSteps"],row["warnings"],row["until"]),({"links":1,"rate":1},2,None))
        self.assertEqual((row["ruleSteps"],row["until"]),({"links":2,"rate":1},now+3720))
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,2)
        self.assertEqual(self.api.api_send_messages.await_count,2)
        self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)
        self.mod.rules.save(12,dict(c,escalation_mode="shared"),1)
        self.assertEqual(self.rook.members.stats()[0]["steps"],3)
        self.rook.members.age(now+86401)
        self.assertEqual(self.rook.members.stats()[0]["ruleSteps"],{"links":1,"rate":1})
        self.rook.reset_inbox()
        self.assertEqual(self.rook.members.stats()[0]["ruleSteps"],{"links":1,"rate":1})

    async def test_older_steps_stay_shared_and_cooldown_survives_switch(self):
        db=self.mod.inbox.db
        db.execute("DROP TABLE discipline")
        db.execute("CREATE TABLE discipline(id INTEGER PRIMARY KEY, gid INTEGER, mid INTEGER, kind TEXT, stamp REAL)")
        now=time.time()
        db.execute("INSERT INTO discipline(gid,mid,kind,stamp) VALUES(12,31,'step',?)",(now,))
        self.rook.reset_inbox()
        self.mod=self.rook.mod
        self.mod.api=self.api
        await self.rook.refresh()
        c=dict(images="warn",files="warn",escalation_warn=["images","files"],escalate=True,
               escalation_mode="per_rule",escalation_steps=["warn","ban_3600","ban_86400"])
        self.mod.rules.save(12,c,0)
        self.arm()
        await self.matched_post(1,"",media="image",name="one.jpg")
        self.api.api_send_messages.assert_not_awaited()
        with patch("time.time",return_value=now+31):
            await self.matched_post(2,"",media="image",name="two.jpg")
        with patch("time.time",return_value=now+62):
            await self.matched_post(3,"",media="file",name="three.pdf")
        row,=self.rook.members.stats()
        self.assertEqual((row["steps"],row["ruleSteps"],row["warnings"]),(3,{"images":1,"files":1},2))
        self.mod.rules.save(12,dict(c,escalation_mode="shared"),1)
        with patch("time.time",return_value=now+93):
            await self.matched_post(4,"",media="image",name="four.jpg")
        self.assertEqual(self.rook.members.stats()[0]["until"],now+93+86400)

    async def test_counted_link_warn_then_blocks_keeps_posts(self):
        steps = ["warn", "ban_3600", "ban_86400"]
        self.mod.rules.save(12, dict(links_action="warn", escalation_warn=["links"], allowed=["trusted.example"],
                                     escalate=True, escalation_steps=steps, offense_days=1), 0)
        self.arm()
        req = dict(op="testEscalation", id=12, revision=1, source="links", scenario="separate", draft={})
        self.assertEqual((await self.rook.action(req))["effects"], steps)
        self.assertEqual((await self.rook.action(dict(req,scenario="burst")))["effects"], ["warn"])
        self.assertTrue((await self.rook.action(dict(req,draft={"escalation_warn":[]})))["excluded"])
        await self.matched_post(1,"https://trusted.example")
        self.api.api_send_messages.assert_not_awaited()
        self.assertFalse(self.rook.members.stats())
        start = time.time()
        for i, offset in enumerate([0, 1, 29, 31, 3632], 2):
            with patch("time.time", return_value=start+offset):
                if offset == 3632:
                    await self.rook.members.expire()
                await self.matched_post(i, f"https://garden.example/{i}")
                row, = self.rook.members.stats()
                self.assertEqual((row["warnings"], row["strikes"]), (1, 0))
                if offset < 30:
                    self.assertEqual((row["steps"], row["until"]), (1, None))
                elif offset == 31:
                    self.assertEqual((row["steps"], row["until"]), (2, start+31+3600))
                else:
                    self.assertEqual((row["steps"], row["until"]), (3, start+3632+86400))
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("avoid sharing links", self.api.api_send_messages.await_args.args[1][0]["msgContent"]["text"])
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.assertEqual([e["action"] for e in self.rook.state()["events"]],["ban","expired","ban"])
        self.rook.members.age(start+3632+86401)
        self.assertEqual(self.rook.members.stats()[0]["steps"], 0)

    async def test_counted_link_burst_shares_one_offense_with_rate_removals(self):
        self.mod.rules.save(12, dict(links_action="warn", escalation_warn=["links"], escalate=True,
                                     limit=2, seconds=5, rate_action="remove"), 0)
        self.arm()
        start = time.time()
        for i in range(10):
            with patch("time.time", return_value=start+i*0.25):
                await self.matched_post(i+1, f"https://garden.example/{i}")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 8)
        self.assertEqual(self.rook.members.stats()[0]["steps"], 1)
        card, = self.rook.state()["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (10, 8))
        self.assertEqual([e["action"] for e in card["burst"]["effects"]], ["warn"])

    async def test_warn_escalation_opt_in_is_per_rule_and_requires_confirmation(self):
        c = dict(images="warn", files="warn", escalation_warn=["files"], escalate=True)
        self.mod.rules.save(12, c, 0)
        self.arm()
        start = time.time()
        await self.matched_post(1, "", media="image", name="pic.jpg")
        await self.matched_post(2, "", media="file", name="file.pdf")
        self.assertEqual(self.rook.members.stats()[0]["steps"], 0)
        self.api.api_send_messages.side_effect = TimeoutError()
        with patch("time.time", return_value=start+31):
            await self.matched_post(3, "", media="file", name="other.pdf")
        self.assertTrue(self.rook.state()["cases"][0]["error"])
        self.assertEqual(self.rook.members.stats()[0]["steps"], 0)
        self.api.api_send_messages.side_effect = None
        with patch("time.time", return_value=start+62):
            await self.matched_post(4, "", media="file", name="next.pdf")
        self.assertEqual(self.rook.members.stats()[0]["steps"], 1)
        self.mod.rules.save(12, dict(c, escalate=False), 1)
        with patch("time.time", return_value=start+93):
            await self.matched_post(5, "", media="file", name="last.pdf")
        row, = self.rook.members.stats()
        self.assertEqual((row["steps"],row["warnings"]), (1,3))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_configured_step_cooldown_and_independent_record_age(self):
        self.mod.rules.save(12,dict(words=["garden"],words_action="remove",escalate=True,
            escalation_steps=["strike","warn","ban_300"],offense_seconds=120,offense_days=7,expire_days=1),0)
        self.arm()
        now=time.time()
        for i,offset in enumerate((0,55,119,120,242),1):
            with patch("time.time",return_value=now+offset):
                await self.matched_post(i,"garden")
                if i<4:
                    self.assertEqual(self.rook.members.stats()[0]["steps"],1)
        self.assertEqual(self.api.api_delete_member_chat_item.await_count,5)
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)
        self.assertEqual(self.rook.members.stats()[0]["until"],now+242+300)
        self.rook.members.age(now+86400+180)
        row=self.rook.members.stats()[0]
        self.assertEqual((row["steps"],row["strikes"],row["warnings"]),(3,0,0))
        self.rook.members.age(now+7*86400+30)
        self.assertEqual(self.rook.members.stats()[0]["steps"],2)

    async def test_step_expiry_keeps_warning_and_burst_simulator_is_isolated(self):
        self.mod.rules.save(12,dict(words=["garden"],words_action="remove",escalate=True,
                                      offense_days=1,expire_days=0),0)
        self.arm()
        before=self.rook.state()["policies"][12]
        req=dict(op="testEscalation",id=12,revision=1,source="words",scenario="separate",
                 draft={"escalation_steps":["strike","ban_300","kick"],"offense_days":7})
        self.assertEqual((await self.rook.action(req))["effects"],["strike","ban_300","kick"])
        self.assertEqual((await self.rook.action(dict(req,scenario="burst")))["effects"],["strike"])
        self.assertEqual((await self.rook.action(dict(req,scenario="daily",draft={})))["effects"],["warn"]*3)
        self.assertTrue((await self.rook.action(dict(req,draft={"escalation_skip":["words"]})))["excluded"])
        self.assertEqual(self.rook.state()["policies"][12],before)
        self.assertFalse(self.rook.members.stats())
        self.api.api_remove_members.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        await self.matched_post(1,"garden")
        self.rook.members.age(time.time()+86401)
        row=self.rook.members.stats()[0]
        self.assertEqual((row["steps"],row["warnings"]),(0,1))

    async def test_burst_and_cooldown_separate_members_and_groups(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike"), 0)
        self.arm()
        await self.matched_post(1, "spam")
        for gid,mid in ((12,32),(13,31)):
            entry = message(101, "spam", gid=gid, mid=mid)
            row = self.mod.inbox.add(entry["chatInfo"]["groupInfo"],entry["chatItem"]["chatDir"]["groupMember"],
                                     "spam", [101], "words", "spam", time.time())
            self.assertTrue(self.rook.members.reserve_notice(gid,mid,row))
            self.mod.inbox.finish_post(self.mod.inbox.get(row),"automatic")
        self.assertEqual(len(self.rook.state()["cases"]), 3)

    async def test_timeout_does_not_repeat_public_warning_or_stop_removals(self):
        self.api.api_send_messages.side_effect = TimeoutError()
        await self.word_event(41, "remove_warn")
        await self.word_event(42, "remove_warn")
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 2)
        state = self.rook.state()
        self.assertEqual(state["cases"][0]["burst"]["effects"], [])
        self.assertEqual([e["action"] for e in state["events"]], ["failed"])

    async def test_unconfirmed_removal_never_proceeds_to_member_action(self):
        for n, action in enumerate(("remove_warn", "remove_strike", "remove_block"), 11):
            await self.word_event(n, action, confirmed=False)
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.assertFalse(self.rook.members.stats())
        self.assertTrue(all(r["error"] for r in self.mod.inbox.list()))

    async def test_confirmed_removal_followup_failure_never_retries_delete(self):
        self.api.api_send_messages.side_effect = TimeoutError()
        await self.word_event(25, "remove_warn")
        self.api.api_delete_member_chat_item.assert_awaited_once()
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.mod.inbox.list()[0]["status"], "automatic")
        self.assertEqual(self.rook.members.history()[0]["action"], "failed")

    async def test_preview_actions_and_off_are_independent(self):
        for n, action in enumerate(("warn", "remove_strike", "remove_block", "remove_warn"), 1):
            await self.word_event(n, action, live=False)
        self.assertEqual(len(self.mod.inbox.list()), 4)
        self.assertFalse(self.rook.members.stats())
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        cfg = dict(words=["tavros"], words_action="off", word_disguises="remove_strike")
        for sample, result in (("Tavros", "Allow"), ("Tаvros", "Review"), ("TAVROS T4vros", "Remove + Strike in Live")):
            verdict = await simulate(cfg, dict(kind="text", text=sample))
            self.assertEqual(verdict["action"], result)
        for invalid in [dict(name_grace=1), dict(name_block_for=502), dict(word_block_for=-1),
                        dict(word_disguises="kick"), dict(name_disguises="remove_warn")]:
            with self.assertRaises(ReviewError):
                validate(invalid)

    async def test_automatic_removal_requires_clear_match_enforce_and_live(self):
        cfg = dict(words=["tavros"], words_action="remove")
        self.mod.rules.save(12, cfg, 0)
        self.arm()
        await self.mod.ingest(message(101, "T@vr0$"))
        self.mod.disarm(12)
        self.mod.rules.save(12, dict(cfg, word_disguises="enforce"), 1)
        await self.mod.ingest(message(102, "T@vr0$"))
        self.arm()
        await self.mod.ingest(message(103, "Tаvros"))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        entry = message(104, "T.4.v.r.0.$")
        self.chat["chatItems"] = [entry["chatItem"]]
        self.api.api_delete_member_chat_item.return_value = [dict(deletedChatItem=entry)]
        await self.mod.ingest(entry)
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [104])
        self.assertEqual(sum(r["status"] == "pending" for r in self.mod.inbox.list()), 3)

    async def act(self, action, **params):
        roster, = await self.rook.action({"op":"roster","id":12})
        row = self.rook.members.find(12,31)
        await self.rook.action({"op":"member","id":12,"action":action,"mid":31,
            "confirm": True,"revision":row["revision"] if row else 0,
            "identity":roster["identity"], "mention":roster["mention"],**params})

    async def test_preview_new_rules_and_member_protection(self):
        await self.rook.action({"op":"rules","id":12,"config":{"words":["stop"],"words_action":"remove"},"revision":0})
        await self.mod.ingest(message(1,"STOP"))
        await self.mod.ingest(message(2,"STOP",gid=21))
        await self.mod.ingest(message(3,"STOP",role="admin"))
        row, = self.mod.inbox.list()
        self.assertEqual((row["gid"], row["planned"]), (12,1))
        for action in ["warn","strike","ban","lift"]:
            with self.assertRaises(ReviewError):
                await self.act(action, duration=0, reason="test")
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.arm()
        with self.assertRaises(ReviewError):
            await self.act("ban", duration=0, identity="different")
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_block_expiry_with_restart_and_preview(self):
        self.arm()
        await self.act("ban",duration=300)
        self.assertTrue(self.member["blockedByAdmin"])
        other=Rook(self.folder, demo=False)
        try:
            other.mod.api=self.api
            with patch("members.time.time",return_value=time.time()+320):
                await other.members.expire()
                self.assertTrue(self.member["blockedByAdmin"])
                other.mod.arm(12)
                await other.members.expire()
                self.assertFalse(self.member["blockedByAdmin"])
                self.assertIsNone(other.members.find(12,31)["until"])
        finally:
            await other.close()

    async def test_strike_warning_and_permanent_ban(self):
        self.arm()
        await self.act("warn", reason="Please stop.")
        room, sent = self.api.api_send_messages.await_args.args
        self.assertEqual(room,["group",12])
        self.assertEqual(sent[0]["mentions"],{"Member 31":31})
        await self.act("strike")
        self.assertEqual(self.rook.members.find(12,31)["strikes"],1)
        await self.act("undo")
        await self.act("ban",duration=0)
        await self.rook.members.expire()
        self.assertTrue(self.member["blockedByAdmin"])
        await self.act("lift")
        self.assertFalse(self.member["blockedByAdmin"])
        self.assertEqual(self.rook.members.find(12,31)["strikes"],0)
        self.assertEqual(self.rook.members.find(12,31)["warnings"],1)

    async def test_ban_expiry_survives_readback_error(self):
        self.arm()
        self.api.api_list_members.side_effect = [[self.member], [self.member], TimeoutError()]
        with self.assertRaisesRegex(ReviewError, "Request accepted"):
            await self.act("ban",duration=300)
        self.assertTrue(self.member["blockedByAdmin"])
        self.api.api_list_members.side_effect = None
        with patch("members.time.time",return_value=time.time()+320):
            await self.rook.members.expire()
        self.assertFalse(self.member["blockedByAdmin"])

    async def test_changed_rules_require_fresh_live_confirmation(self):
        self.mod.rules.save(12, {"images":"remove"}, 0)
        req = {"op":"enable","id":12,"revision":0,"confirm":True}
        with self.assertRaises(ReviewError):
            await self.rook.action(req)
        self.assertFalse(self.mod.live)
        await self.rook.action(dict(req, revision=1))
        self.assertIn(12,self.mod.live)

    async def test_live_roles_and_preview_only_rules(self):
        for role in ("member", "observer", "author", "unknown"):
            self.group["membership"]["memberRole"] = role
            await self.rook.refresh()
            self.assertFalse(self.rook.groups[12]["eligible"])
            with self.assertRaisesRegex(ReviewError, "Moderator"):
                await self.rook.action({"op":"enable","id":12,"confirm":True,"revision":0})
            self.assertNotIn(12,self.mod.live)
        self.group["membership"]["memberRole"] = "member"
        await self.rook.refresh()
        await self.rook.action({"op":"rules","id":12,"revision":0,"config":{"images":"remove"}})
        result = await self.rook.action({"op":"simulate","id":12,"kind":"image","text":"pic.jpg"})
        self.assertEqual(result["action"], "Remove in Live")
        self.assertNotIn(12,self.mod.live)
        for role in ("moderator", "admin", "owner"):
            self.group["membership"]["memberRole"] = role
            await self.rook.action({"op":"enable","id":12,"confirm":True,"revision":1})
            self.assertIn(12,self.mod.live)
            await self.act("strike")
            self.mod.disarm(12)
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_role_event_pauses_only_affected_group_and_never_rearms(self):
        another = message(1,gid=19)["chatInfo"]["groupInfo"]
        self.api.api_list_groups.return_value = [self.group,another]
        self.arm()
        self.mod.arm(19)
        self.group["membership"]["memberRole"] = "member"
        change = message(20)
        change["chatItem"]["content"] = {"rcvGroupEvent":{"type":"userRole","role":"member"}}
        await self.rook.event({"type":"newChatItems","chatItems":[change]})
        self.assertEqual(set(self.mod.live),{19})
        self.assertEqual(self.rook.groups[12]["role"],"member")
        self.group["membership"]["memberRole"] = "admin"
        await self.rook.event({"type":"memberRole","groupInfo":self.group})
        self.assertTrue(self.rook.groups[12]["eligible"])
        self.assertEqual(set(self.mod.live),{19})

    async def test_group_rechecked_before_rule_save_and_member_action(self):
        self.arm()
        self.group["membership"]["memberRole"] = "member"
        with self.assertRaisesRegex(ReviewError, "Moderator"):
            await self.rook.action({"op":"rules","id":12,"confirm":True,"revision":0,"config":{"images":"remove"}})
        self.assertFalse(self.mod.live)
        self.assertEqual(self.mod.rules.get(12)[1],0)
        self.assertFalse(self.rook.groups[12]["eligible"])
        self.arm()
        with self.assertRaisesRegex(ReviewError, "Moderator"):
            await self.act("warn", reason="Hello")
        self.api.api_send_messages.assert_not_awaited()
        self.assertFalse(self.mod.live)

    async def test_feature_specific_gate(self):
        # Exercise an Admin minimum without adding an Admin operation to Rook.
        self.arm()
        self.assertTrue(role_issue("admin","unknown"))
        with patch.dict(REQUIRED_ROLES, {"ban":"admin"}):
            with self.assertRaisesRegex(ReviewError, "Admin"):
                await self.act("ban",duration=300)
            self.api.api_block_members_for_all.assert_not_awaited()
            self.assertIn(12,self.mod.live)
            self.group["membership"]["memberRole"] = "admin"
            await self.act("ban",duration=300)
            self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)

    async def test_external_block_is_not_reversed(self):
        self.arm()
        await self.act("ban",duration=300)
        await self.rook.event({"type":"memberBlockedForAll","groupInfo":self.group,"member":self.member})
        with patch("members.time.time",return_value=time.time()+400):
            await self.rook.members.expire()
        self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)
        with self.assertRaises(ReviewError):
            await self.act("lift")

    async def test_true_join_and_rate_windows(self):
        self.mod.rules.save(12, {"hours":1,"limit":2,"seconds":10},0)
        await self.mod.ingest(message(1,"https://known.example"))
        self.assertFalse(self.mod.inbox.list())
        await self.rook.event({"type":"memberAcceptedByOther","groupInfo":self.group,"member":self.member})
        self.mod.inbox.db.execute("UPDATE arrivals SET joined=joined-1")
        await self.mod.ingest(message(2,"https://new.example"))
        await self.mod.ingest(message(2,"https://new.example"))
        await self.mod.ingest(message(3,"rare"))
        await self.mod.ingest(message(4,"x",mid=32))
        self.assertEqual(sorted(r["kind"] for r in self.mod.inbox.list()),["new","rate"])
        self.mod.inbox.db.execute("UPDATE arrivals SET joined=joined-4000")
        await self.mod.ingest(message(5,"https://old.example"),now=time.time()+15)
        self.assertEqual(len(self.mod.inbox.list()),2)

    async def test_attachment_removal_rechecks_source(self):
        self.mod.rules.save(12,{"images":"remove"},0)
        self.arm()
        post=message(1,"")
        item=post["chatItem"]
        item["content"]["msgContent"]={"type":"image","text":"","image":"small preview"}
        item["file"]={"fileName":"picture.jpg","fileSize":3000,"fileId":4}
        self.chat["chatItems"]=[item]
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":post}]
        await self.mod.ingest(post)
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[1])
        self.assertEqual(self.mod.inbox.list()[0]["status"],"automatic")
        self.api.api_receive_file.assert_not_awaited()
        self.assertNotIn("small preview",str(self.mod.inbox.list()))

    async def test_reported_attachment_without_caption(self):
        self.arm()
        post = message(6,"")
        item = post["chatItem"]
        item["content"]["msgContent"]={"type":"image","text":"","image":"preview"}
        item["file"]={"fileName":"sample.png","fileSize":3000,"fileId":3}
        self.chat["chatItems"]=[item]
        report = message(9,mid=43)
        report["chatItem"]["content"]["msgContent"]={"type":"report","reason":"content"}
        quote = report["chatItem"]["quotedItem"] = {"itemId":6, "chatDir":item["chatDir"],
                                                    "content":{"type":"image","text":""}}
        await self.mod.ingest(report)
        case, = self.mod.inbox.list()
        self.assertEqual((case["mid"],case["media"],case["planned"]), (31,"image",0))
        self.assertIn("sample.png",case["body"])
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":post}]
        await self.mod.remove(case["id"])
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[6])
        quote["itemId"]=7
        await self.mod.ingest(report)
        self.assertEqual(self.mod.inbox.list()[0]["copies"],0)

    async def test_candidate_rule_changes_and_replay(self):
        self.arm()
        req={"op":"rules","id":12,"config":{"limit":1,"rate_action":"remove"},"revision":0}
        with self.assertRaises(ReviewError):
            await self.rook.action(req)
        await self.rook.action(dict(req,confirm=True))
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(req,confirm=True))
        await self.mod.ingest(message(1,"x",age=45))
        await self.mod.ingest(message(2,"y",age=45))
        self.api.api_delete_member_chat_item.assert_not_awaited()
