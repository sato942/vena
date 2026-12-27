# SPDX-License-Identifier: AGPL-3.0-only
"""No Docker, SSH, operator profile or network required."""
from contextlib import nullcontext
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from hosting import agent, backup, restore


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

    def recovered_smp(self):
        source = self.home.parent / "recovery"
        source.mkdir(mode=0o700)
        service = agent.Service("smp", "127.0.0.1", 0, "vena_" + "a"*20)
        (source / "smp.json").write_text(json.dumps(service.storage()))
        for key in agent.VOLUMES["smp"]:
            with tarfile.open(source / (key + ".tar"), "w") as out:
                root = tarfile.TarInfo(".")
                root.type = tarfile.DIRTYPE
                out.addfile(root)
                for name in (("smp-server.ini", "fingerprint") if key == "identity" else ("queue",)):
                    file = tarfile.TarInfo(name)
                    file.size = 4
                    out.addfile(file, io.BytesIO(b"test"))
        return source

    def test_restore_review_is_offline_and_bound_to_backup(self):
        source = self.recovered_smp()
        service, _, files, code = restore.review(source)
        self.assertEqual(service.kind, "smp")
        self.assertEqual(files["state"]["queue"][3], 4)
        self.assertFalse(self.home.exists())
        with (source / "state.tar").open("r+b") as f:
            f.seek(1024)
            f.write(b"edit")
        with self.assertRaises(agent.Check):
            restore.stage(source, code)
        agent.docker.assert_not_called()
        with tarfile.open(source / "identity.tar", "w"):
            pass
        with self.assertRaises(agent.Check):
            restore.review(source)

    def test_restore_requires_private_new_storage_and_stopped_original(self):
        source = self.recovered_smp()
        service, _, _, code = restore.review(source)
        source.chmod(0o755)
        with self.assertRaises(agent.Check):
            restore.review(source)
        source.chmod(0o700)
        agent.docker.return_value = "running"
        with self.assertRaisesRegex(agent.Check, "original"):
            restore.stage(source, code)
        self.home.mkdir(mode=0o700)
        agent.save(service)
        with self.assertRaisesRegex(agent.Check, "already exists"):
            restore.stage(source, code)
        self.assertEqual(agent.load("smp"), service)

    def test_restore_rejects_duplicate_and_unsafe_entries(self):
        for name, kind in (("a", tarfile.REGTYPE), ("../a", tarfile.REGTYPE),
                           ("b", tarfile.SYMTYPE), ("b", tarfile.FIFOTYPE)):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as out:
                out.addfile(tarfile.TarInfo("./a"))
                item = tarfile.TarInfo(name)
                item.type = kind
                out.addfile(item)
            data.seek(0)
            with self.subTest(name=name), self.assertRaises(agent.Check):
                restore.inventory(data)

    def test_operator_restore_requires_prepared_files_and_explicit_matching_review(self):
        source = self.recovered_smp()
        service, _, _, receipt = restore.review(source)
        request = dict(op="plan", service="smp", action="restore", receipt=receipt)
        with self.assertRaises(agent.Check):
            agent.dispatch(request)
        self.home.mkdir(mode=0o700)
        slot = self.home / "restore-smp"
        slot.symlink_to(source, target_is_directory=True)
        with self.assertRaises(agent.Check):
            agent.dispatch(request)
        slot.unlink()
        source.rename(slot)
        for extra in (dict(service="guard"), dict(folder=str(source)), dict(receipt="0"*64),
                      dict(receipt=None), dict(receipt="invalid"), dict(op="apply"), dict(start=True)):
            with self.subTest(extra=extra), self.assertRaises(agent.Check):
                agent.dispatch(dict(request, **extra))
        plan = agent.dispatch(request)
        self.assertEqual(plan["service"], "smp")
        self.assertEqual(plan["files"], 3)
        self.assertTrue(plan["recovery"])
        self.assertNotIn(receipt, json.dumps(plan))
        apply = dict(request, op="apply", ticket=plan["ticket"], until=plan["until"])
        for change in (dict(until=1), dict(until=True), dict(ticket="invalid"), dict(name="other")):
            with self.subTest(change=change), self.assertRaises(agent.Check):
                agent.dispatch(dict(apply, **change))
        agent.docker.assert_not_called()
        self.assertIsNone(agent.load("smp"))
        with (slot / "state.tar").open("r+b") as f:
            f.seek(1024)
            f.write(b"edit")
        with self.assertRaises(agent.Check):
            agent.dispatch(apply)
        agent.docker.assert_not_called()
        agent.save(service)
        with self.assertRaisesRegex(agent.Check, "already exists"):
            agent.dispatch(apply)
        self.assertEqual(agent.load("smp"), service)

    def test_operator_restore_rechecks_source_before_creating_storage(self):
        source = self.recovered_smp()
        self.home.mkdir(mode=0o700)
        receipt = restore.review(source)[3]
        source.rename(self.home / "restore-smp")
        request = dict(op="plan", service="smp", action="restore", receipt=receipt)
        plan = agent.dispatch(request)
        agent.docker.return_value = "running"
        with self.assertRaisesRegex(agent.Check, "original"):
            agent.dispatch(dict(request, op="apply", until=plan["until"], ticket=plan["ticket"]))
        self.assertIsNone(agent.load("smp"))

    def test_recovery_plan_via_isolated_operator_entrypoint(self):
        source = self.recovered_smp()
        receipt = restore.review(source)[3]
        directory = self.home / ".local" / "share" / "vena-host"
        directory.mkdir(mode=0o700, parents=True)
        source.rename(directory / "restore-smp")
        job = dict(op="plan", service="smp", action="restore", receipt=receipt)
        run = subprocess.run([sys.executable, "-I", "-B", agent.__file__], input=json.dumps(job) + "\n",
                             env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, text=True,
                             capture_output=True, check=True, cwd=self.home, timeout=15)
        reply = json.loads(run.stdout)
        self.assertTrue(reply["ok"] and reply["recovery"])
        self.assertEqual(reply["files"], 3)
        self.assertNotIn(receipt, run.stdout + run.stderr)
        self.assertFalse((directory / "smp.json").exists())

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

    def test_failed_service_is_isolated_without_disclosing_configuration(self):
        self.home.mkdir()
        (self.home / "guard.json").write_text("private-invalid-value")
        agent.save(agent.Service("smp", "127.0.0.1", 0, "vena_" + "1"*20))
        agent.save(agent.Service("xftp", "files.example.org", 5, "vena_" + "2"*20))
        with patch.object(agent, "docker", side_effect=["a"*64, '[{"Config":{"Labels":{}}}]', ""]):
            status = agent.dispatch({"op":"status"})
        rows = {s["id"]:s for s in status["services"]}
        self.assertEqual(rows["smp"], dict(id="smp", state="Unavailable", issue="identity"))
        self.assertEqual(rows["guard"], dict(id="guard", state="Unavailable", issue="manifest"))
        self.assertEqual(rows["xftp"]["state"], "Incomplete")
        self.assertNotIn("private", json.dumps(status))
        with self.assertRaisesRegex(agent.Check, "verify"):
            agent.overview(changed="guard")
        with self.assertRaises(ValueError):
            agent.dispatch(dict(op="plan", service="guard", action="restart"))

    def test_bound_checks_use_only_reviewed_diagnostics(self):
        self.home.mkdir()
        s = agent.Service("smp", "chat.example.org", 0, "vena_" + "e"*20)
        agent.save(s)
        state = dict(Status="exited", OOMKilled=True, Error="keep this private")
        row = dict(RestartCount=3, State=state, Config=dict(Labels={}, Image="old:local"))
        with patch.object(agent.Service, "inspect", return_value=row):
            result = agent.dispatch({"op":"status"})["services"][0]
            self.assertEqual((result["issue"],result["restarts"],result["binding"]), ("memory",3,"all"))
            self.assertNotIn("private", json.dumps(result))
            state.update(Status="paused", OOMKilled=False)
            self.assertEqual(agent.service_status(s)["issue"], "paused")
            state.update(Status="running", Health=dict(Status="unhealthy", Log=["private"]))
            guard = agent.Service("guard", "127.0.0.1", 0, "vena_" + "f"*20)
            with patch.object(agent, "build_hash", return_value="a"*64):
                report = agent.service_status(guard)
            self.assertEqual((report["issue"],report["binding"]), ("health","local"))
            self.assertNotIn("private", json.dumps(report))

    def test_update_is_stopped_reviewed_and_source_bound(self):
        self.home.mkdir()
        service = agent.Service("guard", "127.0.0.1", 0, "vena_" + "e"*20)
        (self.home / "guard.json").write_text(json.dumps(service.storage()))
        self.assertEqual(agent.load("guard"), service)
        job = dict(op="plan", service="guard", action="update")
        state = dict(Status="running", StartedAt="s", FinishedAt="f")
        row = dict(Id="a"*64, Image="sha256:old", State=state, Mounts=[],
                   Config=dict(Labels={}, Image="old:local"))
        with patch.object(agent.Service, "inspect", return_value=row), patch.object(
                agent, "check_volumes"), patch.object(agent, "build_hash", return_value="b"*64) as source:
            with self.assertRaises(agent.Check):
                agent.dispatch(job)
            state["Status"] = "exited"
            with patch.object(agent, "docker", return_value="another"):
                with self.assertRaisesRegex(agent.Check, "other users"):
                    agent.dispatch(job)
            for extra in (dict(image="other"), dict(project=service.project), dict(layout="v2")):
                with self.assertRaises(agent.Check):
                    agent.dispatch(dict(job, **extra))
            spec = agent.dispatch(job)
            self.assertFalse(spec["compatible"])
            self.assertEqual(spec["target"], "Source " + "b"*12)
            source.return_value = "c"*64
            with self.assertRaisesRegex(agent.Check, "Plan changed"):
                agent.dispatch(dict(job, op="apply", ticket=spec["ticket"], until=spec["until"]))
            self.assertEqual(agent.load("guard"), service)
            row["Config"]["Labels"][agent.RELEASE] = source.return_value
            with self.assertRaisesRegex(agent.Check, "already installed"):
                agent.dispatch(job)

    def test_rollback_only_with_parked_compatible_container(self):
        active = agent.Service("guard", "127.0.0.1", 0, "vena_" + "b"*20, "vena_" + "a"*20,
                               "a"*64, "vena_" + "b"*20, "b"*64)
        self.assertEqual(active.alternate().alternate(), active)
        self.assertEqual(active.spec()["volumes"]["profile"],
                         {"name": active.project + "_profile", "external": True})
        self.assertEqual(active.spec()["services"]["guard"]["restart"], "no")
        with patch.object(agent, "docker", return_value='[{"Name":"replaced"}]'):
            with self.assertRaisesRegex(agent.Check, "storage owner"):
                agent.check_volumes(active)
        row = dict(State=dict(Status="created", StartedAt="0001-01-01"), Config=dict(Labels={}))
        old = dict(State=dict(Status="exited"), HostConfig=dict(RestartPolicy=dict(Name="no")),
                   Config=dict(Labels={agent.LAYOUT: "v1"}))
        self.assertTrue(agent.can_return(row, old))
        row["State"].update(Status="exited", StartedAt="yesterday")
        self.assertFalse(agent.can_return(row, old))
        row["Config"]["Labels"][agent.LAYOUT] = "v2"
        self.assertFalse(agent.can_return(row, old))
        row["Config"]["Labels"][agent.LAYOUT] = "v1"
        self.assertTrue(agent.can_return(row, old))
        old["HostConfig"]["RestartPolicy"]["Name"] = "always"
        self.assertFalse(agent.can_return(row, old))
