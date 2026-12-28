"""Chat's way to the room, inside Chat's own pod (phase 80), where it answers on 127.0.0.1 only.

/v1/models and /v1/chat/completions answer with the models the room has now. The room keeps
them in the Secret `agentgateway-room`, and a new box gets its first model on the room's first
page, after Chat has started: reading the Secret per request means nothing has to restart.
Calls go straight to the model's server, so the room's per-agent spend limits don't count them.

The first name in the list is `onigiri`: the first of those models (kobo keeps them in name order)
with onigiri.md in front of the conversation. It is listed on a box with no model too, and says
where to give it one. Chat saves that answer and sends it back with every later message, so it is
taken out before a model sees the conversation: a model that reads it repeats it.

Common kinds of keys and tokens (SECRET) are blanked before a model sees them. One that is split up,
encoded, or of a kind not listed gets through, and Chat's own database has what the person typed.

/mcp (only with LOCAL_MCP=1, a box with no sign-in) is kobo's MCP server. With no sign-in kobo
answers it to this machine alone, by the Host a caller names; Chat is held to this machine too
(its route takes 127.0.0.1 and localhost only), so the door names it.

/ergon is ergon's MCP server. Until ergon is installed the door answers in its place with no tools:
Chat shows an error on every message for a connection it can't reach.

With DOOR_KEY set this is a second use, a pod of its own (phase 85): the room's first model, named
`box`, for ergon's workers. It takes calls from other pods, with that key only, and blanks no keys in
them: that would change a worker's file. As for Chat, it puts in the model's real name and settings.
"""
import base64
import hmac
import http.client
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SA = "/var/run/secrets/kubernetes.io/serviceaccount"
STATE = "https://kubernetes.default.svc/api/v1/namespaces/agentgateway/secrets/agentgateway-room"
KOBO = os.environ.get("KOBO_ADDRESS", "http://kobo.kobo.svc.cluster.local")
NO_KEY = {"", "none", "no-auth", "sk-no-auth", "EMPTY"}   # kobo's marks for a server that takes no key
MAX_BODY = 64 * 1024 * 1024   # a chat with pictures in it
ONIGIRI = "onigiri"
NO_MODEL = "I'm onigiri, and I need a model before I can talk."   # how _no_model starts, and how without_no_model knows it
KEY = os.environ.get("DOOR_KEY", "")
BOX = "box"
ERGON = os.environ.get("ERGON_ADDRESS", "http://ergon-serve.ergon.svc.cluster.local:8090")
INSTRUCTIONS = "" if KEY else (Path(__file__).parent / "onigiri.md").read_text().strip()
# Shapes that are keys and nothing else, so ordinary writing is left alone. An AWS secret key has no
# shape of its own, so it goes only with its name beside it.
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)"
    r"|(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|sk-[\w-]{20,}|xox[a-z]-[\w-]{10,}"
    r"|xapp-[\w-]{10,}|A[KS]IA[0-9A-Z]{16}|AIza[\w-]{35}|ya29\.[\w-]{20,}"
    r"|(?i:(?:aws_)?secret_?access_?key)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9/+]{40})", re.S)
_seen: tuple[float, dict] = (0.0, {})


def blank_keys(value):
    """The same request with every key in it replaced. Pictures ({"url": "data:..."}) are left alone."""
    if isinstance(value, str):
        return SECRET.sub("[a key was removed here]", value)
    if isinstance(value, list):
        return [blank_keys(v) for v in value]
    if isinstance(value, dict):
        return {k: v if k == "url" and str(v).startswith("data:") else blank_keys(v) for k, v in value.items()}
    return value


def parts_of(content) -> list:
    """A message's content as a list of parts, whichever of the two shapes it came in."""
    return [{"type": "text", "text": content}] if isinstance(content, str) else content or []


def without_no_model(messages: list) -> list:
    """The conversation without the door's own answer from before the room had a model.

    What the person said on each side of it becomes one message: some models refuse two in a row."""
    out, dropped = [], False
    for m in messages:
        said = m.get("content")
        if m.get("role") == "assistant" and not m.get("tool_calls") and "".join(p.get("text") or "" for p in parts_of(said)).startswith(NO_MODEL):
            dropped = True
            continue
        if dropped and out and out[-1].get("role") == m.get("role") == "user":
            before = out[-1].get("content")
            both = f"{before}\n\n{said}" if isinstance(before, str) and isinstance(said, str) else parts_of(before) + parts_of(said)
            out[-1] = {**m, "content": both}
        else:
            out.append(m)
        dropped = False
    return out


def as_onigiri(messages: list) -> list:
    """onigiri.md first, with any system messages joined to it: some models take only one."""
    parts = [INSTRUCTIONS]
    for m in messages:
        if m.get("role") == "system":
            said = m.get("content") or ""
            parts += [said] if isinstance(said, str) else [p.get("text") or "" for p in said]
    return [{"role": "system", "content": "\n\n".join(p for p in parts if p)},
            *(m for m in messages if m.get("role") != "system")]


def models_from(state: dict) -> dict[str, dict]:
    """name -> {label, upstream, base, key, extra} for every model in the OpenAI shape."""
    out = {}
    for row in (state.get("models") or {}).values():
        params = row.get("litellm_params") or {}
        route, _, upstream = str(params.get("model") or "").partition("/")
        if route != "openai" or not upstream or not row.get("model_name"):
            continue   # Vertex and Bedrock sign each call as the cloud's own identity
        base = str(params.get("api_base") or "https://api.openai.com/v1").rstrip("/")
        if urlsplit(base).path in ("", "/"):
            base += "/v1"
        key = str(params.get("api_key") or "")
        out[row["model_name"]] = {
            "label": (row.get("model_info") or {}).get("label") or upstream, "upstream": upstream,
            "base": base, "key": "" if key in NO_KEY else key, "extra": params.get("extra_body") or {},
        }
    return out


def read_state() -> dict:
    token = open(f"{SA}/token").read()
    request = urllib.request.Request(STATE, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=10, context=ssl.create_default_context(cafile=f"{SA}/ca.crt")) as r:
            data = json.load(r).get("data") or {}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}   # the room has been given no model yet
        raise
    return json.loads(base64.b64decode(data.get("state.json", "")) or "{}")


def models() -> dict[str, dict]:
    global _seen
    if time.monotonic() - _seen[0] > 3 or not _seen[1]:
        _seen = (time.monotonic(), models_from(read_state()))
    return _seen[1]


class Door(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):   # the probe would fill the log
        if self.path != "/healthz":
            sys.stderr.write(f"{self.command} {self.path} {args[1] if len(args) > 1 else ''}\n")

    def _json(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, code: int, message: str) -> None:
        self._json(code, {"error": {"message": message}})

    def _no_model(self, stream: bool) -> None:
        """onigiri's one answer on a box with no model Chat can use."""
        text = (f"{NO_MODEL} Open {os.environ.get('ROOM') or 'the room'} and give it one: a key from Anthropic or OpenAI, or the "
                "address of a model you run. (Chat can't use a model on Bedrock or Vertex.) Then come back and say hello again.")
        reply = {"id": "no-model", "created": int(time.time()), "model": ONIGIRI}
        if not stream:
            return self._json(200, {**reply, "object": "chat.completion", "choices": [
                {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for delta, end in (({"role": "assistant", "content": text}, None), ({}, "stop")):
            piece = {**reply, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
            self.wfile.write(f"data: {json.dumps(piece)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def _pass(self, url: str, body: bytes | None, headers: dict[str, str]) -> None:
        """Send the request on and stream the answer back as it comes."""
        to = urlsplit(url)
        kind = http.client.HTTPSConnection if to.scheme == "https" else http.client.HTTPConnection
        conn = kind(to.hostname, to.port, timeout=600)
        started = False
        try:
            conn.request(self.command, to.path + (f"?{to.query}" if to.query else ""), body=body, headers=headers)
            answer = conn.getresponse()
            self.send_response(answer.status)
            for name, value in answer.getheaders():
                if name.lower() not in ("connection", "transfer-encoding", "keep-alive", "server", "date"):
                    self.send_header(name, value)
            self.end_headers()
            started = True
            while chunk := answer.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except OSError as e:
            if started:
                return   # one side hung up mid-answer; the status line has already gone out
            self._error(502, f"{to.hostname} did not answer: {e}")
        finally:
            conn.close()

    def _forwarded(self) -> dict[str, str]:
        return {k: v for k, v in self.headers.items()
                if k.lower() in ("accept", "content-type", "last-event-id") or k.lower().startswith("mcp-")}

    def _ergon(self, body: bytes | None) -> None:
        """ergon's MCP server with the caller's own sign-in, or an empty one when ergon isn't installed."""
        to = urlsplit(ERGON)
        try:
            socket.getaddrinfo(to.hostname, to.port)
        except socket.gaierror:
            return self._no_ergon(body)
        keep = self._forwarded()
        if self.headers.get("Authorization"):
            keep["Authorization"] = self.headers["Authorization"]
        self._pass(f"{ERGON}/work/mcp", body, keep)

    def _no_ergon(self, body: bytes | None) -> None:
        if self.command != "POST":
            return self._error(405, "POST only")
        try:
            call = json.loads(body or b"")
            method, params = call["method"], call.get("params") or {}
            if not isinstance(method, str) or not isinstance(params, dict):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._error(400, "not a JSON-RPC request")
        if "id" not in call:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        answers = {"initialize": {"protocolVersion": params.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                                  "serverInfo": {"name": "ergon", "version": "not installed"}},
                   "tools/list": {"tools": []}, "ping": {}}
        out = {"result": answers[method]} if method in answers else {"error": {"code": -32601, "message": "ergon isn't installed"}}
        self._json(200, {"jsonrpc": "2.0", "id": call["id"], **out})

    def _box(self, path: str, body: bytes | None) -> None:
        """The room's first model, for ergon's workers."""
        given = self.headers.get("Authorization") or ""
        if not hmac.compare_digest(given.encode(), f"Bearer {KEY}".encode()):
            return self._error(401, "wrong key")
        listing = path == "/v1/models" and self.command == "GET"
        if not listing and (path != "/v1/chat/completions" or self.command != "POST"):
            return self._error(404, "not found")
        try:
            asked = {"model": BOX} if listing else json.loads(body or b"{}")
            named = asked.get("model")
        except (ValueError, AttributeError):
            return self._error(400, "not a chat request")
        if named != BOX:
            return self._error(404, f"the only model here is {BOX}")
        try:
            model = next(iter(models().values()), None)
        except (OSError, ValueError) as e:
            return self._error(502, f"the room's models could not be read: {e}")
        if model is None:
            return self._error(503, "the room has no model yet; give it one in kobo's settings")
        if listing:
            return self._json(200, {"object": "list", "data": [{"id": BOX, "object": "model", "owned_by": "room"}]})
        self._send_to(model, asked)

    def _send_to(self, model: dict, asked: dict) -> None:
        headers = {"Content-Type": "application/json", "Accept": self.headers.get("Accept") or "*/*"}
        if model["key"]:
            headers["Authorization"] = f"Bearer {model['key']}"
        sent = json.dumps({**model["extra"], **asked, "model": model["upstream"]}).encode()
        self._pass(f"{model['base']}/chat/completions", sent, headers)

    def _handle(self) -> None:
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/healthz":
            return self._json(200, {"ok": True})
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            return self._error(413, "too large")
        body = self.rfile.read(size) if size else None
        if KEY:
            return self._box(path, body)
        if path == "/ergon":
            return self._ergon(body)
        if path == "/mcp" and os.environ.get("LOCAL_MCP") == "1":
            return self._pass(f"{KOBO}/mcp/", body, {**self._forwarded(), "Host": "127.0.0.1"})
        try:
            known = models()
        except (OSError, ValueError) as e:
            return self._error(502, f"the room's models could not be read: {e}")
        if path == "/v1/models" and self.command == "GET":
            return self._json(200, {"object": "list", "data": [
                {"id": ONIGIRI, "name": ONIGIRI, "object": "model", "owned_by": "room"}, *(
                {"id": name, "name": m["label"], "object": "model", "owned_by": "room"} for name, m in known.items() if name != ONIGIRI)]})
        if path == "/v1/chat/completions" and self.command == "POST":
            try:
                asked = blank_keys(json.loads(body or b"{}"))
                onigiri = asked.get("model") == ONIGIRI
                model = next(iter(known.values()), None) if onigiri else known.get(asked.get("model"))
                if asked.get("messages"):
                    asked["messages"] = without_no_model(asked["messages"])
                if onigiri:
                    asked["messages"] = as_onigiri(asked.get("messages") or [])
            except (ValueError, AttributeError, TypeError):
                return self._error(400, "not a chat request")
            if model is None and onigiri:
                return self._no_model(bool(asked.get("stream")))
            if model is None:
                return self._error(404, "the room has no such model")
            return self._send_to(model, asked)
        self._error(404, "not found")

    do_GET = do_POST = do_DELETE = _handle


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0" if KEY else "127.0.0.1", int(os.environ.get("PORT", "9099"))), Door).serve_forever()
