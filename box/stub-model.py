# A stand-in model for the build's seed boot (box/build.sh), used when the build is given none.
# It speaks just enough of the OpenAI API for the install to make and start onigiri: it lists one
# model and answers every chat with the same line, streamed or not. Each request is logged, so the
# build log shows what the install asked a model for.
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "bento-stub"
REPLY = "This is the build's stand-in model; it has nothing to say."


class Stub(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 (the base class names it so)
        print("stub-model:", format % args, file=sys.stderr, flush=True)

    def send_json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            self.send_json(200, {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "bento"}]})
        else:
            self.send_json(404, {"error": {"message": f"the stub has no {self.path}"}})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            self.send_json(400, {"error": {"message": "the body is not JSON"}})
            return
        if not isinstance(body, dict):
            self.send_json(400, {"error": {"message": "the body is not a JSON object"}})
            return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self.send_json(404, {"error": {"message": f"the stub has no {self.path}"}})
            return
        made = int(time.time())
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for delta, finish in (({"role": "assistant", "content": REPLY}, None), ({}, "stop")):
                chunk = {"id": "stub", "object": "chat.completion.chunk", "created": made, "model": MODEL,
                         "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self.send_json(200, {"id": "stub", "object": "chat.completion", "created": made, "model": MODEL,
                             "choices": [{"index": 0, "finish_reason": "stop",
                                          "message": {"role": "assistant", "content": REPLY}}],
                             "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


ThreadingHTTPServer(("0.0.0.0", 8000), Stub).serve_forever()
