"""bento-check's tool check (overlays/check/tools.py): what counts as an answered call, and what as a refused
one. A call that merely failed must never pass for a refusal, or a broken tool path would look guarded."""
import importlib.util
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

spec = importlib.util.spec_from_file_location("tools", Path(__file__).parents[1] / "overlays/check/tools.py")
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


def listening(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/mcp"


def says(status, body, kind="application/json"):
    """A server that gives every request this one answer."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return listening(Handler)


# The test server itself: it answers its own token and no other.
os.environ["CHECK_TOKEN"] = "right"
made = {}
real = ThreadingHTTPServer.serve_forever
ThreadingHTTPServer.serve_forever = lambda self, *a: made.update(server=self)
tools.serve(0)
ThreadingHTTPServer.serve_forever = real
threading.Thread(target=made["server"].serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{made['server'].server_port}/mcp"
assert tools.call(url, "echo", "hello", "right") == ("answered", "hello for None")
assert tools.call(url, "", "x", "right") == ("answered", "")
assert tools.call(url, "echo", "hello", "wrong")[0] == "refused"
assert tools.call(url, "echo", "hello", None)[0] == "refused"

error = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "no"}}).encode()
events = b'event: message\ndata: {"jsonrpc":"2.0","method":"notifications/message"}\n\ndata: ' + error + b"\n\n"
broken = error.replace(b"-32602", b"-32603")   # "upstream unreachable" and the like: nobody said no
assert tools.call(says(200, error), "echo", "x", "t")[0] == "refused"
assert tools.call(says(200, error.replace(b"-32602", b"-32001")), "echo", "x", "t")[0] == "refused"
assert tools.call(says(200, events, "text/event-stream"), "echo", "x", "t")[0] == "refused"
assert tools.call(says(400, error), "echo", "x", "t")[0] == "refused"
for status, body in ((200, broken), (400, broken), (400, b"bad request"), (500, b"oops"), (404, b""), (502, error), (200, b"not json"), (200, b"")):
    assert tools.call(says(status, body), "echo", "x", "t")[0] == "failed", (status, body)
assert tools.call("http://127.0.0.1:1/mcp", "echo", "x", "t")[0] == "failed"
print("tool calls are read right")
