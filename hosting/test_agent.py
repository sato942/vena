# SPDX-License-Identifier: AGPL-3.0-only
"""No Docker, SSH, operator profile or network required."""
from contextlib import nullcontext
import json
import tarfile
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from hosting import agent, backup


class HostingTests(TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.home = Path(sandbox.name) / "operator"
        for change in (
            patch.object(agent, "HOME", self.home),
            patch.object(agent, "preflight", return_value={"free": 9, "total": 50}),
            patch.object(agent, "docker", return_value=""),
            patch.object(agent, "check_port"),
            patch.object(agent, "exclusive", nullcontext),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.task = dict(op="plan", action="install", service="xftp", quota=5, name="127.0.0.1")

    def test_review_only(self):
        self.assertFalse(agent.dispatch({"op": "status"})["services"])
        spec = agent.dispatch(self.task)
        self.assertEqual(spec["quota"], 5)
        self.assertFalse(self.home.exists())
        with self.assertRaises(agent.Check):
            agent.dispatch(dict(self.task, quota=6, op="apply", ticket=spec["ticket"], until=spec["until"]))
        with self.assertRaises(agent.Check):
            agent.dispatch(dict(self.task, op="apply", ticket=spec["ticket"], until=1))
        self.assertFalse(self.home.exists())

    def test_reject_unexpected_inputs(self):
        for edit in (dict(name="../app"), dict(name="0.0.0.0"), dict(name="-oProxyCommand=x"),
                     dict(name="example.org:443"), dict(name="test.org\n"), dict(quota=8),
                     dict(quota=True), dict(service="guard"), dict(service="../smp"),
                     dict(action="delete"), dict(port=123), dict(op="address")):
            with self.subTest(edit=edit), self.assertRaises(agent.Check):
                agent.dispatch(dict(self.task, **edit))
        self.assertFalse(self.home.exists())

    def test_exposure_and_credentials(self):
        for kind in ("xftp", "smp", "guard"):
            server = agent.Service(kind, "127.0.0.1", int(kind == "xftp"), "vena_" + "0"*20)
            spec = server.spec()
            self.assertEqual(list(spec["services"]), [kind])
            entry = spec["services"][kind]
            self.assertTrue(entry["ports"][0].startswith("127.0.0.1:"))
            self.assertNotIn("PASS", entry.get("environment", {}))
            self.assertNotIn("docker.sock", json.dumps(spec))
            if kind == "guard":
                self.assertTrue(entry["read_only"])
            else:
                self.assertIn("@sha256:", entry["image"])
                self.assertIn("openssl rand", entry["entrypoint"][2])
        with self.assertRaises(agent.Check):
            agent.Service("guard", "bot.example.org", 0, "vena_" + "0"*20)

    def test_backup_rejects_live_storage_and_changed_keys(self):
        self.home.mkdir()
        server = agent.Service("smp", "127.0.0.1", 0, "vena_" + "b"*20)
        agent.save(server)
        job = dict(op="plan", action="backup", service="smp")
        state = {"Status": "running", "StartedAt": "start", "FinishedAt": "stop"}
        row = {"Id": "a"*64, "State": state, "Mounts": []}
        with patch.object(agent.Service, "inspect", return_value=row), patch.object(
                agent, "backup_tools", return_value={"fingerprint": lambda home: "a"*40}):
            with self.assertRaises(agent.Check):
                agent.dispatch(job)
            state["Status"] = "exited"
            with patch.object(agent, "docker", return_value="another container"):
                with self.assertRaisesRegex(agent.Check, "other users"):
                    agent.dispatch(job)
            plan = agent.dispatch(job)
            review = dict(job, op="apply", ticket=plan["ticket"], until=plan["until"])
            with patch.object(agent, "backup_tools", return_value={"fingerprint": lambda home: "b"*40}):
                with self.assertRaisesRegex(agent.Check, "Plan changed"):
                    agent.dispatch(review)
            with self.assertRaises(agent.Check):
                agent.dispatch(dict(job, path="/tmp/path"))
            with self.assertRaises(agent.Check):
                agent.dispatch(dict(job, action="restore"))
            state["StartedAt"] = "new"
            with self.assertRaisesRegex(agent.Check, "Plan changed"):
                agent.dispatch(review)

    def test_unsafe_recovery_members_are_refused(self):
        path = self.home.parent / "archive.tar"
        for name, kind in (("../escape", tarfile.REGTYPE), ("/absolute", tarfile.REGTYPE),
                           ("link", tarfile.SYMTYPE), ("hard", tarfile.LNKTYPE), ("pipe", tarfile.FIFOTYPE)):
            with tarfile.open(path, "w") as target:
                entry = tarfile.TarInfo(name)
                entry.type = kind
                target.addfile(entry)
            with self.subTest(name=name), self.assertRaises(backup.InvalidBackup):
                backup.check_tar(path)

    def test_foreign_container_and_storage(self):
        s = agent.Service("smp", "127.0.0.1", 0, "vena_" + "a"*20)
        self.home.mkdir()
        agent.save(s)
        with patch.object(agent, "docker", side_effect=["a"*64, '[{"Config":{"Labels":{}}}]']):
            with self.assertRaisesRegex(agent.Check, "Unrecognized"):
                s.inspect()
        with self.assertRaises(FileExistsError):
            agent.save(s)
        with self.assertRaises(agent.Check):
            agent.dispatch(dict(op="plan", action="install", service="smp", name="127.0.0.1"))
