# SPDX-License-Identifier: AGPL-3.0-only
"""Use disposable loopback listeners, temporary certificates and no real chat profile."""
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import patch

from aiohttp import ClientSession, DummyCookieJar, web
from app import Rook, make_app
from rook_access import Access, issue_local_code
import rook_runtime


class Paths(TestCase):
    def test_installed_profiles_and_override(self):
        home = Path.home()
        with (patch.dict(os.environ, {"LOCALAPPDATA":str(home),"XDG_DATA_HOME":str(home)},clear=True),
              patch.object(rook_runtime,"FROZEN",True), patch.object(Path,"home",return_value=home)):
            for host, sub in [("win32","Rook"),("darwin","Library/Application Support/Rook"),("linux","rook")]:
                with patch("sys.platform",host):
                    self.assertEqual(rook_runtime.data_directory(),home/sub)
            os.environ["ROOK_DATA_DIR"]=str(home/"alt")
            self.assertEqual(rook_runtime.data_directory(),(home/"alt").resolve())

    def test_no_partial_remote_configuration(self):
        for url in ("http://rook.example:8443", "https://rook.example/login", "https://user@rook.example",
                    "https://rook.example:18473", "https://0.0.0.0", "https://rook.example/#secret"):
            with self.assertRaises(SystemExit):
                Access.configure(SimpleNamespace(port=18473,remote_url=url,tls_key="k",tls_cert="c"))
        with self.assertRaises(SystemExit):
            Access.configure(SimpleNamespace(port=18473,remote_url="https://rook.example:8443"))


class DeviceTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.rook=Rook(self.base,demo_only=True)
        self.session=ClientSession(cookie_jar=DummyCookieJar())
        self.addAsyncCleanup(self.session.close)

    def listener(self):
        sock=socket.socket()
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1",0))
        return sock

    async def start(self, secure=False, container=False):
        local=self.listener()
        port=local.getsockname()[1]
        self.url=f"http://127.0.0.1:{port}"
        self.access=Access(port,container=container,bootstrap=self.base/"code")
        if secure:
            remote=self.listener()
            self.remote=f"https://127.0.0.1:{remote.getsockname()[1]}"
            cert,key=self.base/"test.pem",self.base/"test.key"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                            "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                            "-keyout",str(key),"-out",str(cert)],capture_output=True,check=True)
            self.access,ctx=Access.configure(SimpleNamespace(port=port,remote_url=self.remote,tls_cert=cert,tls_key=key))
            self.client_tls=ssl.create_default_context(cafile=str(cert))
        runner=web.AppRunner(make_app(self.rook,port,self.access),access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.SockSite(runner,local).start()
        if secure:
            await web.SockSite(runner,remote,ssl_context=ctx).start()

    async def test_default_and_manifest(self):
        await self.start()
        async with self.session.get(self.url+"/api/state") as response:
            state=await response.json()
            self.assertFalse(any(state["access"].values()))
        for headers in ({"Origin":"https://other.example"},{"Host":"localhost"},{"Sec-Fetch-Site":"cross-site"}):
            async with self.session.get(self.url+"/api/state",headers=headers) as response:
                self.assertEqual(response.status,403)
        async with self.session.get(self.url+"/app.webmanifest") as response:
            manifest=await response.json(content_type=None)
            self.assertEqual(manifest["display"],"standalone")
            for item in manifest["icons"]:
                async with self.session.get(self.url+item["src"]) as icon:
                    self.assertEqual(icon.content_type,"image/png")
        async with self.session.post(self.url+"/api/action",json={"op":"pairDevice"},headers={"X-Rook":self.rook.token}) as response:
            self.assertEqual(response.status,403)

    async def test_container_code_and_signout(self):
        await self.start(container=True)
        code=issue_local_code(self.access.bootstrap)
        headers={"Origin":self.url}
        async with self.session.get(self.url+"/api/state") as res:
            self.assertEqual(res.status,401)
        async with self.session.post(self.url+"/api/login",json={"code":code},headers=headers) as res:
            self.assertEqual(res.status,200)
            headers["Cookie"]=res.headers["Set-Cookie"].split(";")[0]
        self.assertFalse(self.access.bootstrap.exists())
        for method,path,status in [("GET","state",200),("POST","logout",200),("GET","state",401)]:
            async with self.session.request(method,self.url+"/api/"+path,headers=headers) as res:
                self.assertEqual(res.status,status)

    @skipUnless(shutil.which("openssl"),"Test certificate needs OpenSSL")
    async def test_https_pair_expiry_and_revocation(self):
        await self.start(secure=True)
        async def call(path, data=None, **headers):
            method="POST" if data is not None else "GET"
            return await self.session.request(method,self.remote+path,ssl=self.client_tls,
                headers={"Origin":self.remote,**headers},json=data)
        for path in ("/api/state","/api/thumbnail/1","/api/action"):
            async with await call(path) as response:
                self.assertEqual(response.status,401)
                self.assertNotIn(self.rook.token,await response.text())
        async with await call("/") as response:
            self.assertIn("One-time code",await response.text())
        old=self.access.pair()["code"]
        self.access.pending=(self.access.pending[0],time.monotonic()-1)
        async with await call("/api/login",{"code":old}) as response:
            self.assertEqual(response.status,401)
        headers={"X-Rook":self.rook.token}
        async with self.session.post(self.url+"/api/action",json={"op":"pairDevice"},headers=headers) as response:
            pair=(await response.json())["result"]
            self.assertEqual(pair["url"],self.remote)
        login={"code":pair["code"]}
        async with await call("/api/login",login) as response:
            raw=response.headers["Set-Cookie"]
            for flag in ("__Host-rook=", "Secure", "HttpOnly", "SameSite=Strict"):
                self.assertIn(flag,raw)
            cookie=raw.split(";")[0]
        async with await call("/api/login",login) as response:
            self.assertEqual(response.status,401)
        async with await call("/api/state",Cookie=cookie) as response:
            data=await response.json()
            self.assertTrue(data["access"]["remote"])
            self.assertFalse(data["access"]["canPair"])
            self.assertEqual(response.headers["Cache-Control"],"no-store")
        for op in ("quit","pairDevice","revokeDevices","pairRoom","revokeRoom"):
            async with await call("/api/action",{"op":op,"confirm":True},Cookie=cookie,**headers) as response:
                self.assertEqual(response.status,403)
        async with await call("/api/action",{"op":"reset"},Cookie=cookie) as response:
            self.assertEqual(response.status,403)
        async with self.session.post(self.url+"/api/action",json={"op":"revokeDevices","confirm":True},headers=headers) as res:
            self.assertEqual(res.status,200)
        async with await call("/api/state",Cookie=cookie) as response:
            self.assertEqual(response.status,401)
        self.assertFalse(self.rook.mod.live)

    async def test_pairing_is_throttled(self):
        await self.start(container=True)
        for i in range(11):
            async with self.session.post(self.url+"/api/login",json={"code":"wrong"},headers={"Origin":self.url}) as res:
                self.assertEqual(res.status,401 if i<10 else 429)
