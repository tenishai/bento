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
assert ask("GET", "/v1/models") == (200, b'{"object": "list", "data": []}')
# A model given after Chat started is there on the next look.
door.read_state = lambda: state
code, data = ask("GET", "/v1/models")
assert [m["id"] for m in json.loads(data)["data"]] == ["mine", "free"], data

code, data = ask("POST", "/v1/chat/completions", {"model": "mine", "messages": [], "stream": True}, Cookie="secret")
assert (code, data) == (200, b"data: one\n\ndata: [DONE]\n\n"), (code, data)
assert seen["path"] == "/v1/chat/completions" and seen["auth"] == "Bearer k-1" and seen["cookie"] is None, seen
assert seen["body"] == {"think": False, "model": "org/m-1", "messages": [], "stream": True}, seen
ask("POST", "/v1/chat/completions", {"model": "free", "messages": []})
assert seen["path"] == "/v1/chat/completions" and seen["auth"] is None, seen
assert ask("POST", "/v1/chat/completions", {"model": "gone"})[0] == 404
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
print("chat ok")
