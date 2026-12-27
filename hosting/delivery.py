# SPDX-License-Identifier: AGPL-3.0-only
"""Disposable SDK exercise. Run inside the Linux lab container, with no persistent volumes."""
import asyncio
from contextlib import AsyncExitStack
import json
from pathlib import Path
import secrets
import signal
import sys
import tempfile
import traceback

from simplex_chat.api import ChatApi, SqliteDb
from simplex_chat.types import CC


def require(condition):
    if not condition:
        raise ValueError()


async def event(chat, kind):
    async with asyncio.timeout(35):
        while True:
            msg = await chat.recv_chat_event()
            if msg and msg["type"] == kind:
                return msg


async def received(chat, kind):
    async with asyncio.timeout(40):
        while True:
            msg = await event(chat, "newChatItems")
            for entry in msg["chatItems"]:
                item = entry["chatItem"]
                content = item["content"].get("msgContent", {})
                if content.get("type") == kind and item["chatDir"]["type"] == "directRcv":
                    return item


async def profile(root, stack, name, servers):
    folder = root / name
    folder.mkdir()
    api = await ChatApi.init(SqliteDb(str(folder / "chat"), secrets.token_hex(32)))
    stack.push_async_callback(api.close)
    user = await api.api_create_active_user({"displayName": name, "fullName": ""})
    await api.send_chat_cmd("/_temp_folder " + str(folder))
    await api.start_chat()
    for proto in ("smp", "xftp"):
        await api.send_chat_cmd("/" + proto + " " + servers[proto])
    data = await api.send_chat_cmd("/_servers " + str(user["userId"]))
    for proto in ("smp", "xftp"):
        enabled = [s["server"] for group in data["userServers"] for s in group[proto + "Servers"]
                   if s["enabled"] and not s["deleted"]]
        require(enabled == [servers[proto]])
    return api, user["userId"]


async def delivery(servers):
    with tempfile.TemporaryDirectory() as working:
        root = Path(working)
        async with AsyncExitStack() as stack:
            sender, uid = await profile(root, stack, "Cedar", servers)
            receiver, _ = await profile(root, stack, "Linden", servers)
            print("configured", flush=True)
            response = await sender.send_chat_cmd(CC.APIAddContact_cmd_string(
                dict(userId=uid, incognito=False)))
            invitation = response["connLinkInvitation"]["connFullLink"]
            require(await receiver.api_connect_active_user(invitation) == "invitation")
            a, _ = await asyncio.gather(event(sender, "contactConnected"), event(receiver, "contactConnected"))
            direct = ["direct", a["contact"]["contactId"]]
            text = secrets.token_hex(12)
            await sender.api_send_messages(direct, [{"msgContent": {"type": "text", "text": text}, "mentions": {}}])
            item = await received(receiver, "text")
            require(item["content"]["msgContent"]["text"] == text)
            print("delivered", flush=True)

            data = secrets.token_bytes(384 * 1024)
            sample = root / "out.bin"
            sample.write_bytes(data)
            sent = await sender.api_send_messages(direct, [{"msgContent": {"type": "file", "text": ""},
                                                           "mentions": {}, "fileSource": {"filePath": str(sample)}}])
            offer = (await received(receiver, "file"))["file"]
            if offer.get("fileProtocol") in ("xftp", "XFTP", "smp", "SMP"):
                print("protocol", offer["fileProtocol"], flush=True)
            target = root / "in.bin"
            response = await receiver.send_chat_cmd(CC.ReceiveFile_cmd_string(dict(
                fileId=offer["fileId"], userApprovedRelays=True, storeEncrypted=False, filePath=str(target))))
            require(response["type"] == "rcvFileAccepted")
            # Check the actual XFTP completion and exact data. The generated
            # protocol enum alone cannot establish that the transfer happened.
            upload, result = await asyncio.gather(event(sender, "sndFileCompleteXFTP"),
                                                  event(receiver, "rcvFileComplete"))
            require(upload["chatItem"]["chatItem"]["file"]["fileId"] == sent[0]["chatItem"]["file"]["fileId"])
            require(result["chatItem"]["chatItem"]["file"]["fileId"] == offer["fileId"])
            require(target.read_bytes() == data)
            print("matched", flush=True)


if __name__ == "__main__":
    signal.alarm(125)
    try:
        asyncio.run(delivery(json.load(sys.stdin)))
    except Exception as e:
        # Never log command data, authentication material or invitation links.
        print("failed", type(e).__name__, getattr(e, "error_type", None), getattr(e, "store_error_type", None),
              *(t.lineno for t in traceback.extract_tb(e.__traceback__)
                                            if t.filename == "<string>"), flush=True)
