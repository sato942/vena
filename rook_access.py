# SPDX-License-Identifier: AGPL-3.0-only
"""Optional authenticated HTTPS access. Ordinary desktop use stays on loopback."""
import base64
from collections import deque
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import secrets
import ssl
import tempfile
import time

from aiohttp import web
import segno
from yarl import URL

from rook_runtime import ROOT


PAIR_SECONDS = 300
SESSION_SECONDS = 12 * 3600
PUBLIC = {"/rook.css", "/login.js", "/rook.svg", "/icon-192.png", "/icon-512.png",
          "/app.webmanifest", "/sw.js", "/offline.html", "/LICENSE", "/health"}


def new_code():
    return "-".join(secrets.token_hex(2).upper() for _ in range(5))


def digest(text):
    return sha256(text.replace("-", "").strip().upper().encode()).hexdigest()


def issue_local_code(path):
    """Called inside the container. The one-time secret never enters its logs."""
    code = new_code()
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        stream.write(digest(code))
    os.replace(stream.name, path)
    return code


class Access:
    def __init__(self, port, *, container=False, bootstrap=None, origin=None):
        self.local = f"http://127.0.0.1:{port}"
        self.container = container
        self.bootstrap = bootstrap
        self.origin = origin
        self.sessions = {}
        self.attempts = {True: deque(), False: deque()}
        self.pending = None

    @classmethod
    def configure(cls, options):
        container = os.environ.get("ROOK_CONTAINER") == "1"
        origin = getattr(options, "remote_url", None)
        cert, key = getattr(options, "tls_cert", None), getattr(options, "tls_key", None)
        tls = None
        if any((origin, cert, key)):
            if not all((origin, cert, key)):
                raise SystemExit("Remote access needs --remote-url, --tls-cert and --tls-key.")
            try:
                url = URL(origin)
                if (url.scheme != "https" or not url.host or url.user is not None or url.password is not None
                        or url.path != "/" or url.query_string or url.fragment or not url.port
                        or url.port == options.port or url.host in {"0.0.0.0", "::"}):
                    raise ValueError
                origin = str(url.origin())
            except ValueError:
                raise SystemExit("Use an HTTPS origin with a separate port, such as https://rook.example:8443.")
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.minimum_version = ssl.TLSVersion.TLSv1_2
            tls.load_cert_chain(cert, key)
        return cls(options.port, container=container, bootstrap=Path("/tmp/rook-local.code"),
                   origin=origin), tls

    def describe(self, request):
        return {"remote": request.secure, "signOut": request.secure or self.container,
                "canPair": bool(self.origin) and not request.secure}

    def pair(self):
        code = new_code()
        self.pending = (digest(code), time.monotonic() + PAIR_SECONDS)
        image = BytesIO()
        # Only the address is in the QR. The separate code is never in a URL.
        segno.make_qr(self.origin + "/").save(image, kind="png", scale=6)
        return {"url": self.origin, "code": code, "seconds": PAIR_SECONDS,
                "qr": "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii")}

    def revoke(self):
        self.pending = None
        self.sessions = {k: v for k, v in self.sessions.items() if not v[0]}

    def consume(self, code, secure):
        if not isinstance(code, str) or not code.isascii() or not 1 <= len(code) <= 40:
            return False
        if secure:
            if (not self.pending or self.pending[1] <= time.monotonic()
                    or not secrets.compare_digest(self.pending[0], digest(code))):
                return False
            self.pending = None
            return True
        if not self.container:
            return False
        try:
            if (not 0 <= time.time() - self.bootstrap.stat().st_mtime < PAIR_SECONDS
                    or not secrets.compare_digest(self.bootstrap.read_text("ascii"), digest(code))):
                return False
            self.bootstrap.unlink()
            return True
        except (OSError, UnicodeError):
            return False

    async def login(self, request, cookie):
        if request.content_type != "application/json" or not request.headers.get("Origin"):
            raise web.HTTPForbidden()
        now = time.monotonic()
        window = self.attempts[request.secure]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= 10:
            return web.json_response({"message": "Wait a minute before trying again."}, status=429)
        window.append(now)
        try:
            payload = await request.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(payload, dict) or not self.consume(payload.get("code"), request.secure):
            return web.json_response({"message": "Invalid or expired code. Request a new one."}, status=401)
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (request.secure, time.monotonic() + SESSION_SECONDS)
        response = web.json_response({"ok": True})
        response.set_cookie(cookie, token, httponly=True, secure=request.secure,
                            samesite="Strict", path="/", max_age=SESSION_SECONDS)
        return response

    def authorized(self, request):
        if not request.secure and not self.container:
            return True
        cookie = "__Host-rook" if request.secure else "rook_local"
        session = self.sessions.get(request.cookies.get(cookie, ""))
        return bool(session and session[0] == request.secure and session[1] > time.monotonic())

    async def gate(self, request, handler):
        origin = self.origin if request.secure else self.local
        if not origin or request.host != origin.split("://",1)[1] or request.headers.get("Origin", origin) != origin:
            raise web.HTTPForbidden()
        if request.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            raise web.HTTPForbidden()
        # This single route authenticates a room credential inside the bot lock.
        # It never grants a web session or routes to the administrator API.
        if request.path == "/api/room" and request.method == "POST":
            return await handler(request)
        if request.headers.get("Authorization", "").startswith("Vena-Room "):
            raise web.HTTPForbidden()
        if request.secure or self.container:
            cookie = "__Host-rook" if request.secure else "rook_local"
            now = time.monotonic()
            self.sessions = {k:v for k,v in self.sessions.items() if v[1] > now}
            token = request.cookies.get(cookie, "")
            if request.path == "/api/login" and request.method == "POST":
                return await self.login(request, cookie)
            if not self.authorized(request):
                if request.path == "/":
                    return web.FileResponse(ROOT / "web" / "login.html")
                if request.path not in PUBLIC:
                    return web.json_response({"message": "Sign in again."}, status=401)
            elif request.path == "/api/logout" and request.method == "POST":
                if request.headers.get("Origin") != origin:
                    raise web.HTTPForbidden()
                self.sessions.pop(token, None)
                response = web.json_response({"ok": True})
                response.set_cookie(cookie, "", path="/", secure=request.secure, httponly=True,
                                    samesite="Strict", max_age=0)
                return response
        return await handler(request)
