"""Chat's way to the room, inside Chat's own pod (127.0.0.1 only; phase 80).

/v1/models and /v1/chat/completions answer with the models the room has now. The room keeps
them in the Secret `agentgateway-room`, and a new box gets its first model on the room's first
page, after Chat has started: reading the Secret per request means nothing has to restart.
Calls go straight to the model's server, so the room's per-agent spend limits don't count them.

The first name in the list is `onigiri`: the room's first model with onigiri.md in front of the
conversation. It is listed on a box with no model too, and says where to give it one.

Keys and tokens in a conversation are blanked before any model sees them. Chat's own database
still has what the person typed.

/mcp (only with LOCAL_MCP=1, a box with no sign-in) is kobo's MCP server. With no sign-in kobo
answers it to this machine alone, by the Host a caller names; Chat is held to this machine too
(its route takes 127.0.0.1 and localhost only), so the door names it.
"""
import base64
import http.client
import json
import os
import re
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
# Shapes that are keys and nothing else, so ordinary writing is left alone.
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|sk-[\w-]{20,}|xox[a-z]-[\w-]{10,}"
    r"|xapp-[\w-]{10,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35})", re.S)
_seen: tuple[float, dict] = (0.0, {})


def blank_keys(value):
    """The same messages with every key in them replaced. Pictures (data: addresses) are left alone."""
    if isinstance(value, str):
        return value if value.startswith("data:") else SECRET.sub("[a key was removed here]", value)
    if isinstance(value, list):
        return [blank_keys(v) for v in value]
    if isinstance(value, dict):
        return {k: blank_keys(v) for k, v in value.items()}
    return value


def as_onigiri(messages: list) -> list:
    """onigiri.md first, joined with a system message already there: some models take only one."""
    text = (Path(__file__).parent / "onigiri.md").read_text().strip()
    if messages and messages[0].get("role") == "system" and isinstance(messages[0].get("content"), str):
        return [{**messages[0], "content": f"{text}\n\n{messages[0]['content']}"}, *messages[1:]]
    return [{"role": "system", "content": text}, *messages]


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
        """onigiri's one answer on a box that has been given no model."""
        text = ("I'm onigiri, and I need a model before I can talk. Open "
                f"{os.environ.get('ROOM') or 'the room'} and it asks for one: a key from Anthropic or OpenAI, or the "
                "address of a model you run. Then come back and say hello again.")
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

    def _handle(self) -> None:
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/healthz":
            return self._json(200, {"ok": True})
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            return self._error(413, "too large")
        body = self.rfile.read(size) if size else None
        if path == "/mcp" and os.environ.get("LOCAL_MCP") == "1":
            keep = {k: v for k, v in self.headers.items()
                    if k.lower() in ("accept", "content-type", "last-event-id") or k.lower().startswith("mcp-")}
            return self._pass(f"{KOBO}/mcp/", body, {**keep, "Host": "127.0.0.1"})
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
                asked = json.loads(body or b"{}")
                onigiri = asked.get("model") == ONIGIRI
                model = next(iter(known.values()), None) if onigiri else known.get(asked.get("model"))
                asked["messages"] = blank_keys(asked.get("messages") or [])
                if onigiri:
                    asked["messages"] = as_onigiri(asked["messages"])
            except (ValueError, AttributeError, TypeError):
                return self._error(400, "not a chat request")
            if model is None and onigiri:
                return self._no_model(bool(asked.get("stream")))
            if model is None:
                return self._error(404, "the room has no such model")
            headers = {"Content-Type": "application/json", "Accept": self.headers.get("Accept") or "*/*"}
            if model["key"]:
                headers["Authorization"] = f"Bearer {model['key']}"
            sent = json.dumps({**model["extra"], **asked, "model": model["upstream"]}).encode()
            return self._pass(f"{model['base']}/chat/completions", sent, headers)
        self._error(404, "not found")

    do_GET = do_POST = do_DELETE = _handle


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "9099"))), Door).serve_forever()
