"""Chat's door against a stand-in model server and kobo, and which CHAT_URL values turn Chat on."""
import http.client
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "overlays/chat"))
import door  # noqa: E402

seen = {}


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def do_POST(self):
        seen.update(path=self.path, host=self.headers["Host"], auth=self.headers.get("Authorization"),
                    cookie=self.headers.get("Cookie"), body=json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b"data: one\n\ndata: [DONE]\n\n")


def serve(handler) -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


up = serve(Upstream)
port = serve(door.Door)


def ask(method, path, body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, json.dumps(body) if body is not None else None, headers)
    r = c.getresponse()
    return r.status, r.read()


def row(name, model, **params):
    return {"model_name": name, "litellm_params": {"model": model, **params}, "model_info": {"label": name.upper()}}


state = {"models": {
    "a": row("mine", "openai/org/m-1", api_base=f"http://127.0.0.1:{up}/v1", api_key="k-1", extra_body={"think": False}),
    "b": row("free", "openai/m-2", api_base=f"http://127.0.0.1:{up}", api_key="no-auth"),
    "c": row("cloud", "vertex_ai/m-3"),
}}
door.read_state = lambda: {}
code, data = ask("GET", "/v1/models")
assert [m["id"] for m in json.loads(data)["data"]] == ["onigiri"], data
# With no model onigiri says where to give it one, streamed or not.
os.environ["ROOM"] = "https://room.example:8443"
hello = {"model": "onigiri", "messages": [{"role": "user", "content": "hi"}]}
code, data = ask("POST", "/v1/chat/completions", hello)
assert code == 200 and "https://room.example:8443" in json.loads(data)["choices"][0]["message"]["content"], data
code, data = ask("POST", "/v1/chat/completions", {**hello, "stream": True})
lines = data.decode().strip().split("\n\n")
assert "https://room.example:8443" in json.loads(lines[0][6:])["choices"][0]["delta"]["content"], data
assert json.loads(lines[1][6:])["choices"][0]["finish_reason"] == "stop" and lines[2] == "data: [DONE]", data
assert not seen, seen
# A model given after Chat started is there on the next look.
door.read_state = lambda: state
code, data = ask("GET", "/v1/models")
assert [m["id"] for m in json.loads(data)["data"]] == ["onigiri", "mine", "free"], data

code, data = ask("POST", "/v1/chat/completions", {"model": "mine", "messages": [], "stream": True}, Cookie="secret")
assert (code, data) == (200, b"data: one\n\ndata: [DONE]\n\n"), (code, data)
assert seen["path"] == "/v1/chat/completions" and seen["auth"] == "Bearer k-1" and seen["cookie"] is None, seen
assert seen["body"] == {"think": False, "model": "org/m-1", "messages": [], "stream": True}, seen
ask("POST", "/v1/chat/completions", {"model": "free", "messages": []})
assert seen["path"] == "/v1/chat/completions" and seen["auth"] is None, seen
assert ask("POST", "/v1/chat/completions", {"model": "gone"})[0] == 404

# onigiri is the room's first model with its instructions in front, in one system message.
words = (ROOT / "overlays/chat/onigiri.md").read_text().strip()
ask("POST", "/v1/chat/completions", hello)
assert seen["body"]["model"] == "org/m-1" and seen["body"]["messages"] == [{"role": "system", "content": words}, *hello["messages"]], seen
ask("POST", "/v1/chat/completions", {**hello, "messages": [{"role": "system", "content": "Be kind."}, *hello["messages"]]})
assert [m["role"] for m in seen["body"]["messages"]] == ["system", "user"], seen
assert seen["body"]["messages"][0]["content"] == f"{words}\n\nBe kind.", seen
ask("POST", "/v1/chat/completions", {**hello, "messages": [{"role": "system", "content": [{"type": "text", "text": "Be kind."}]},
                                                           *hello["messages"], {"role": "system", "content": "Be brief."}]})
assert seen["body"]["messages"] == [{"role": "system", "content": f"{words}\n\nBe kind.\n\nBe brief."}, *hello["messages"]], seen

# The answer from before there was a model stays in Chat's conversation. No model sees it, under any name,
# and what the person said around it is one message. Anything else that speaks of a model is left alone.
door.read_state, door._seen = lambda: {}, (0.0, {})
told = json.loads(ask("POST", "/v1/chat/completions", hello)[1])["choices"][0]["message"]
door.read_state, door._seen = lambda: state, (0.0, {})
def user(content): return {"role": "user", "content": content}  # noqa: E302, E704
def text(content): return {"type": "text", "text": content}  # noqa: E302, E704
picture = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
near = {"role": "assistant", "content": "You asked why I said: " + told["content"]}
calls = {**told, "tool_calls": [{"id": "1", "type": "function", "function": {"name": "f", "arguments": "{}"}}]}
fine = {"role": "assistant", "content": "Hello."}
for sent, want in [
    ([user("hi"), told, user("now?")], [user("hi\n\nnow?")]),
    ([user("hi"), told, user("now?"), told, user("and now?")], [user("hi\n\nnow?\n\nand now?")]),
    ([user("hi"), {**told, "content": [text(told["content"])]}, user("now?")], [user("hi\n\nnow?")]),
    ([user("hi"), told, user([text("this?"), picture])], [user([text("hi"), text("this?"), picture])]),
    ([user("hi"), fine, user("a"), told, user("b"), fine, user("c")], [user("hi"), fine, user("a\n\nb"), fine, user("c")]),
    ([told, user("hi")], [user("hi")]),
    ([user("hi"), near, user("now?")], None), ([user("a"), user("b")], None), ([user(told["content"])], None),
    ([user("hi"), calls, {"role": "tool", "tool_call_id": "1", "content": "ok"}, user("now?")], None),
]:
    for name in ("onigiri", "mine"):
        assert ask("POST", "/v1/chat/completions", {"model": name, "messages": sent})[0] == 200
        got = seen["body"]["messages"]
        assert (got[1:] if name == "onigiri" else got) == (want or sent), (name, sent, got)

# No model sees a key a person pastes. Built from halves, so no scanner takes this file for a leak.
keys = [a + b for a, b in [("ghp_", "a1B2" * 9), ("github_pat_", "a1B2_" * 9), ("glpat-", "a1B2-" * 5), ("sk-ant-", "api03-" + "x9-Y" * 12),
                           ("sk-", "proj-" + "x9Y" * 12), ("xoxb-", "123-456-abc"), ("AKIA", "ABCD" * 4), ("AIza", "a1B2x" * 7),
                           ("ASIA", "ABCD" * 4), ("ya29.", "a0Bx-" * 8), ("aws_secret_access_key = ", "a1B/" * 10),
                           ("-----BEGIN PGP PRIVATE", " KEY BLOCK-----\nabc\n-----END PGP PRIVATE KEY BLOCK-----"),
                           ("-----BEGIN RSA PRIVATE", " KEY-----\nabc\n-----END RSA PRIVATE KEY-----")]]
for key in keys:
    ask("POST", "/v1/chat/completions", {"model": "mine", "messages": [
        {"role": "user", "content": f"use {key}, ok"}, {"role": "user", "content": [{"type": "text", "text": key}]},
        {"role": "user", "content": f"data: {key}"}, {"role": "user", "content": f"TOKEN_{key}"}], "metadata": {"note": key}})
    assert [m["content"] for m in seen["body"]["messages"]] == [
        "use [a key was removed here], ok", [{"type": "text", "text": "[a key was removed here]"}],
        "data: [a key was removed here]", "TOKEN_[a key was removed here]"], seen
    assert seen["body"]["metadata"] == {"note": "[a key was removed here]"}, seen
plain = ["ask-me-about-the-long-task-list-for-monday", "the ghp_ prefix", "where is my secret access key: in the vault?",
         [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AKIA" + "ABCD" * 4}}]]
ask("POST", "/v1/chat/completions", {"model": "mine", "messages": [{"role": "user", "content": p} for p in plain]})
assert [m["content"] for m in seen["body"]["messages"]] == plain, seen
assert ask("POST", "/v1/chat/completions", [])[0] == 400

# kobo's MCP server only on a box with no sign-in, under this machine's name.
door.KOBO = f"http://127.0.0.1:{up}"
assert ask("POST", "/mcp", {})[0] == 404
os.environ["LOCAL_MCP"] = "1"
assert ask("POST", "/mcp", {"id": 1}, Cookie="secret")[0] == 200
assert seen["host"] == "127.0.0.1" and seen["path"] == "/mcp/" and seen["cookie"] is None, seen


def chat_on(chat, room=""):
    env = {**os.environ, "CHAT_URL": chat, "ROOM_URL": room}
    return subprocess.run(["bash", "-c", ". ./env.sh; set -eu; chat_on"], cwd=ROOT, env=env, capture_output=True).returncode == 0


room = "https://192.168.1.20:8443"
for chat, at, want in [
    ("", "", False), ("http://127.0.0.1:8081", "", True), ("http://localhost:8081/", "", True),
    ("http://192.168.1.20:8081", "", False), ("http://127.0.0.1", "", False), ("http://127.0.0.1:8081/x", "", False),
    ("http://127.0.0.1:8081", room, False), ("https://192.168.1.20:8444", room, True), ("https://192.168.1.20:8444/", room + "/", True),
    ("https://192.168.1.21:8444", room, False), (room, room, False), ('https://192.168.1.20:8444"', room, False),
]:
    assert chat_on(chat, at) is want, (chat, at, want)
# ergon's tools: none until ergon is there, then its own server's, with the caller's sign-in.
rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
door.ERGON = "http://ergon-serve.invalid:8090"
assert json.loads(ask("POST", "/ergon", rpc)[1])["result"] == {"tools": []}
assert ask("POST", "/ergon", {"jsonrpc": "2.0", "method": "notifications/initialized"})[0] == 202
assert "error" in json.loads(ask("POST", "/ergon", {**rpc, "method": "tools/call"})[1])
assert ask("GET", "/ergon")[0] == 405 and ask("POST", "/ergon", [])[0] == 400
door.ERGON = f"http://127.0.0.1:{up}"
ask("POST", "/ergon", rpc, Authorization="Bearer person", Cookie="secret")
assert (seen["path"], seen["auth"], seen["cookie"]) == ("/work/mcp", "Bearer person", None), seen
# The same door for ergon's workers: one model, one key, and what they send is passed on whole.
door.KEY = "worker-key"
key, fake = {"Authorization": "Bearer worker-key"}, "ghp_" + "a" * 36
work = {"model": "box", "messages": [{"role": "user", "content": fake}]}
seen.clear()
for wrong in ({}, {"Authorization": "Bearer other"}, {"Authorization": "worker-key"}):
    assert ask("POST", "/v1/chat/completions", work, **wrong)[0] == 401 and not seen, wrong
assert ask("POST", "/v1/chat/completions", work, **key)[0] == 200
assert seen["auth"] == "Bearer k-1" and seen["body"]["model"] == "org/m-1" and seen["body"]["messages"] == work["messages"], seen
assert ask("POST", "/v1/chat/completions", {**work, "model": "mine"}, **key)[0] == 404
assert [m["id"] for m in json.loads(ask("GET", "/v1/models", **key)[1])["data"]] == ["box"]
assert ask("POST", "/ergon", rpc, **key)[0] == ask("POST", "/mcp", rpc, **key)[0] == 404
door._seen = (0.0, {}); door.read_state = lambda: {}
assert ask("POST", "/v1/chat/completions", work, **key)[0] == ask("GET", "/v1/models", **key)[0] == 503   # the setup page asks this way
door.KEY = ""
print("chat ok")

# Chat's connections: writing one of ours leaves the other, and a person's own, as they are.
import asyncio, os, types  # noqa: E401, E402
kept = {"tool_server.connections": []}
class Config:  # noqa: E302
    get = staticmethod(lambda key, default=None: asyncio.sleep(0, kept.get(key, default)))
    upsert = staticmethod(lambda new: asyncio.sleep(0, kept.update(new)))
for name, has in (("open_webui.models.config", {"Config": Config}), ("open_webui.utils.oauth", {"encrypt_data": str, "get_oauth_client_info_with_dynamic_client_registration": None})):
    sys.modules[name] = types.ModuleType(name); vars(sys.modules[name]).update(has)
os.environ |= {"ERGON_SETUP_TOKEN": "a", "ERGON_SERVE_TOKEN": "b"}
def connect(*argv):  # noqa: E302
    sys.argv = ["connect.py", "http://chat", "http://kobo", "none", *argv]
    exec(compile((ROOT / "overlays/chat/connect.py").read_text(), "connect.py", "exec"), {"__name__": "x"})
    return [(c.get("info") or {}).get("id") for c in kept["tool_server.connections"]]
kept["tool_server.connections"] = [{"info": {"id": "mine"}}, {"url": "no id"}]
assert connect("off", "kobo") == ["mine", None, "kobo"]
kept["tool_server.connections"][2]["config"]["function_name_filter_list"] = "edited"
kept["models.default_metadata"] = {"toolIds": ["server:mcp:kobo", "theirs"], "other": 1}   # an older box
assert connect("on", "ergon") == ["mine", None, "kobo", "ergon-setup", "ergon"]
assert kept["models.default_metadata"] == {"toolIds": ["server:mcp:kobo", "theirs", "server:mcp:ergon-setup", "server:mcp:ergon"], "other": 1}
assert connect("ergon", "ergon") == ["mine", None, "kobo", "ergon"]
assert kept["tool_server.connections"][2]["config"]["function_name_filter_list"] == "edited"
assert connect("off", "kobo,ergon") == ["mine", None, "kobo"]
assert kept["models.default_metadata"]["toolIds"] == ["server:mcp:kobo", "theirs"]
assert kept["tool_server.connections"][2]["config"]["function_name_filter_list"] != "edited"
print("connections ok")
