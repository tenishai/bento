"""The parts of bento-check's tool check (phases/99-verify.sh), one command each. It proves that an agent can
call a tool through agentgateway and bab, and that a call nobody allowed is refused.

  serve   a small MCP server: `echo` reads, `change` writes. It prints each tool call that reaches it.
  config  the gateway's file for that server and one agent, written by kobo's own code
  connect, allow, remove   the test connection at bab, through kobo's own client
  call    one tool call, from wherever it is run, with the caller's own token

kobo is imported only by the commands that run in its image: `call` runs in an agent's pod.
"""
import json
import os
import sys
import urllib.error
import urllib.request

ID = "bento-check"          # the connection's name at bab, there only while the check runs
READ, WRITE = "echo", "change"
TOKEN_FILE = "/var/run/secrets/tool-gateway/token"  # where an agent's pod has its token for the gateway


# ---- the test server

def reply(message, agent):
    """The server's answer to one JSON-RPC message; None for one that takes no answer."""
    method, params = message.get("method"), message.get("params") or {}
    if "id" not in message:
        return None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": ID, "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": "bento-check's test tool", "annotations": {"readOnlyHint": name == READ},
                             "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}} for name in (READ, WRITE)]}
    elif method == "tools/call":
        print(f"called {params.get('name')} by {agent}", flush=True)
        result = {"content": [{"type": "text", "text": f"{(params.get('arguments') or {}).get('text')} for {agent}"}]}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": f"no {method}"}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def serve(port=8099):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    token = os.environ["CHECK_TOKEN"]

    class Server(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body=None):
            data = b"" if body is None else json.dumps(body).encode()
            self.send_response(code)
            if data:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.send(405)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            # The connection's token: bab adds it, and no agent has it.
            if self.headers.get("Authorization") != f"Bearer {token}":
                return self.send(401)
            answer = reply(json.loads(body), self.headers.get("X-Agent"))
            self.send(202 if answer is None else 200, answer)

    ThreadingHTTPServer(("0.0.0.0", port), Server).serve_forever()


# ---- in kobo's image

def connection():
    """The test server as kobo would keep it, had an admin connected it."""
    from kobo_api.models import AdminIntegration

    return AdminIntegration(id=ID, vendor="mcp", name=ID, base_access="write", spec={
        "auth": "mcp_server", "url": f"http://{os.environ.get('POD_IP', '127.0.0.1')}:8099/mcp",
        "identity": {"owner": ID}, "tools": {"read": [READ], "write": [WRITE]}})


def room():
    """kobo's client for bab, and the person who runs this room, whom bab lets approve."""
    import yaml
    from kobo_api import bab

    with open(os.environ["KOBO_CONFIG"]) as f:
        config = yaml.safe_load(f)
    return bab.HttpxBabClient(config["bab_url"], os.environ[bab.TOKEN_ENV]), (config.get("operators") or [config.get("home_person")])[0]


def config(agent, path):
    import yaml
    from kobo_api import admin_integrations, agentgateway_admin, gateway_lane

    with open(os.environ["KOBO_CONFIG"]) as f:
        carrier = yaml.safe_load(f)["bab_url"]
    row, lane = connection(), gateway_lane.server_lane(ID, gateway_lane.MCP_READ)
    state = {"targets": {admin_integrations.gateway_target_name(row): admin_integrations.mcp_server_target_spec(row)},
             "grants": [{"persona": agent, "scopes": list(lane.scopes), "allowed_handlers": list(lane.handlers)}]}
    with open(path, "w") as f:
        f.write(agentgateway_admin.render(state, carrier=carrier))


def connect():
    from kobo_api import admin_integrations, bab, gateway_lane

    remove()  # one an interrupted check left behind
    client, person = room()
    spec = admin_integrations.service_spec(connection(), bab.whole_permissions(client, "mcp", person), gateway_lane.Lanes())
    client.put_integration(ID, "mcp", spec, bab.all_permissions(client, "mcp", person), person,
                           credential={"token": os.environ["CHECK_TOKEN"]})


def allow(agent):
    from kobo_api import gateway_lane

    client, person = room()
    asked = client.request(agent, ID, [gateway_lane.MCP_READ], "bento-check: removed when the check ends", person)
    done = client.decide([asked["id"]], "approve", None, person)
    if [d.get("status") for d in done] != ["approved"]:
        sys.exit(f"bab did not allow it: {done}")


def remove():
    """Takes the connection away, and with it the access given on it."""
    from kobo_api import bab

    client, person = room()
    try:
        client.delete_integration(ID, person)
    except bab.ServiceRefused as e:
        if e.status != 404:
            raise


# ---- wherever a call is made from

def post(url, token, body, session=None):
    """One MCP request: the message it is answered with (None for none) and the session."""
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               **({"Authorization": f"Bearer {token}"} if token else {}), **({"Mcp-Session-Id": session} if session else {})}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=15) as r:
        session = r.headers.get("Mcp-Session-Id") or session
        if "text/event-stream" not in (r.headers.get("Content-Type") or ""):
            data = r.read()
            return (json.loads(data) if data.strip() else None), session
        for line in r:  # the answer is the event with our id; a server may send others first
            if line.startswith(b"data:") and line[5:].strip():
                message = json.loads(line[5:])
                if message.get("id") == body.get("id"):
                    return message, session
    return None, session


# The JSON-RPC errors that say no: bab's, and agentgateway's for a tool the caller may not use (which comes as an
# HTTP 400). Any other error is a call that failed.
NO = (-32001, -32602)


def says_no(message):
    error = message.get("error") if isinstance(message, dict) else None
    return isinstance(error, dict) and error.get("code") in NO


def call(url, tool, text, token):
    """How a call ended: `answered`, `refused` (somebody said no) or `failed` (nobody could say), and what was said."""
    try:
        said, session = post(url, token, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": ID, "version": "1"}}})
        if said and "result" in said and tool:
            post(url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
            said, _ = post(url, token, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                        "params": {"name": tool, "arguments": {"text": text}}}, session)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            no = e.code in (401, 403) or (e.code == 400 and says_no(json.loads(body)))
        except ValueError:
            no = False
        return ("refused" if no else "failed"), f"HTTP {e.code} {body[:300]}"
    except (OSError, ValueError) as e:
        return "failed", f"{type(e).__name__}: {e}"
    if not said:
        return "failed", "no answer"
    if "error" in said:
        return ("refused" if says_no(said) else "failed"), str(said["error"])[:300]
    result = said.get("result") or {}
    words = " ".join(c.get("text", "") for c in result.get("content") or [])
    return ("failed" if result.get("isError") else "answered"), words


def main(argv):
    command, args = argv[0], argv[1:]
    if command == "call":  # URL TOOL TEXT [none]: a TOOL of "" only signs in; `none` sends no token
        token = None
        if args[3:] != ["none"]:
            with open(TOKEN_FILE) as f:
                token = f.read().strip()
        print(*call(*args[:3], token))
    else:
        {"serve": serve, "config": config, "connect": connect, "allow": allow, "remove": remove}[command](*args)


if __name__ == "__main__":
    main(sys.argv[1:])
