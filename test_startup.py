# SPDX-License-Identifier: AGPL-3.0-only
"""Startup and demo checks using temporary folders and a loopback server."""
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from aiohttp import ClientSession, web

import app


class StartupTests(IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.options = SimpleNamespace(open=True, demo_only=True, demo=False, connect=False, port=0)

    async def serve(self, rook, *, require_chat=False):
        # Pick an unused port before building the app's exact loopback Host check.
        sock = socket.socket()
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))
        self.options.port = sock.getsockname()[1]
        runner = web.AppRunner(app.make_app(rook, self.options.port, require_chat=require_chat), access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.SockSite(runner, sock).start()

    async def test_hosted_health_needs_an_open_chat(self):
        rook = app.Rook(self.folder, demo=False)
        await self.serve(rook, require_chat=True)
        rook.error = "Private profile detail"
        async with ClientSession() as client:
            for mode, connected, status in (("offline", False, 503), ("starting", True, 503),
                                            ("preview", True, 200), ("preview", False, 503)):
                rook.mode = mode
                rook.mod.api = object() if connected else None
                async with client.get(f"http://127.0.0.1:{self.options.port}/health") as response:
                    self.assertEqual(response.status, status)
                    self.assertEqual(await response.text(), "OK" if status == 200 else "Unavailable")

    async def test_demo_only_rejects_connected_window(self):
        rook = app.Rook(self.folder, demo=False)
        rook.mode = "preview"
        await self.serve(rook)
        with patch("webbrowser.open") as launch, patch.object(app, "STATE", self.folder):
            with self.assertRaisesRegex(SystemExit, "port"):
                await app.run(self.options)
            launch.assert_not_called()

    async def test_demo_only_reopens_isolated_window(self):
        rook = app.Rook(self.folder, demo_only=True)
        await self.serve(rook)
        with patch("webbrowser.open") as launch, patch.object(app, "STATE", self.folder):
            await app.run(self.options)
            launch.assert_called_once_with(f"http://127.0.0.1:{self.options.port}/")
        self.assertEqual(list(self.folder.iterdir()), [])

    async def test_reset_demo_stays_isolated(self):
        rook = app.Rook(self.folder, demo_only=True)
        self.addAsyncCleanup(rook.close)
        before = rook.token
        await rook.action({"op": "reset"})
        self.assertNotEqual(rook.token, before)
        with self.assertRaises(app.ReviewError):
            await rook.action({"op": "connect"})
        self.assertTrue(rook.state()["demoOnly"])
        self.assertFalse(rook.mod.live or rook.replies.on or rook.mod.recipient or rook.daily)
        self.assertIsNone(rook.worker)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_mode_compatibility(self):
        sample = dict(token="sample", mode="demo", demoOnly=False)
        self.assertFalse(app.can_reopen(self.options, sample))
        self.options.demo_only = False
        self.options.demo = True
        self.assertTrue(app.can_reopen(self.options, sample))
        self.assertFalse(app.can_reopen(self.options, dict(sample, mode="preview")))
        self.options.demo = False
        self.options.connect = True
        self.assertFalse(app.can_reopen(self.options, sample))
        self.assertTrue(app.can_reopen(self.options, dict(sample, mode="preview")))
