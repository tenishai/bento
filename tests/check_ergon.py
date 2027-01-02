"""ergon's setup page: its routes, and rights that stop at ergon's namespaces."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "overlays/ergon"))
from routes import manifests  # noqa: E402


def routes(mode):
    return [(r, d["metadata"]["namespace"]) for d in manifests(mode, "setup", "tok") if d["kind"] == "IngressRoute" for r in d["spec"]["routes"]]


for mode in ("sign-in", "local"):
    top = {r["match"].split("&& ")[-1]: (r["priority"], ns) for r, ns in routes(mode)}
    setup, work = "(Path(`/work/setup`) || PathPrefix(`/work/setup/`))", "(Path(`/work`) || PathPrefix(`/work/`))"
    assert top[setup] == (200, "ergon-setup"), mode                       # the setup page always wins its own path
    assert {r["priority"] for r, _ in routes(mode) if r["match"].endswith(work)} == {50, 100}, mode   # ergon before it for the rest
    assert all(("Host(`127.0.0.1`)" in r["match"]) == (mode == "local") for r, _ in routes(mode)), mode
# ergon's token is added on one route: reading the page, on this machine.
assert "tok" not in str(manifests("sign-in", "setup", "tok"))
added = [r for r, _ in routes("local") if r.get("middlewares")]
assert len(added) == 1 and "Method(`GET`)" in added[0]["match"] and "Prefix" not in added[0]["match"] and "mcp" not in added[0]["match"]

# Setup turned off: ergon keeps its own routes, and the setup page has none.
for mode in ("sign-in", "local"):
    assert {d["metadata"]["namespace"] for d in manifests(mode, "ergon", "tok")} == {"ergon"}, mode

docs = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/helper.yaml").read_text()) if d]
assert not [d for d in docs if d["kind"].startswith("Cluster")]
for d in docs:
    assert d["metadata"]["namespace"] in ("ergon-setup", "ergon", "ergon-runners"), d["metadata"]
    for rule in d.get("rules", []):
        assert "*" not in str(rule) and not {"escalate", "bind", "impersonate"} & set(rule["verbs"]), rule
fixed = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/cluster-scoped.yaml").read_text()) if d]
assert [d["kind"] for d in fixed] == ["Namespace", "Namespace", "ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"]
assert "containers[0].image in [@IMAGES@]" in str(fixed)
assert "metadata.name in ['runner-prudence', 'runner-temperance', 'runner-constance']" in fixed[2]["spec"]["validations"][0]["expression"]
# The room's model is read by one account, by name; the way to sero is sero's lane for programs only.
model = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/model.yaml").read_text()) if d]
assert [d["rules"] for d in model if d["kind"] == "Role"] == [[{"apiGroups": [""], "resources": ["secrets"], "resourceNames": ["agentgateway-room"], "verbs": ["get"]}]]
lane = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/sero-lane.yaml").read_text()) if d]
assert [r["match"] for d in lane if d["kind"] == "IngressRoute" for r in d["spec"]["routes"]] == ["PathPrefix(`/api/service/`)"]
caller = next(c for c in yaml.safe_load((ROOT / "overlays/sero/config.yaml").read_text())["service_callers"] if c["name"] == "ergon-setup")
assert caller["namespaces"] == ["ergon"]
print("ergon's setup page: routes and rights are as they should be")

# A box whose address changed: only the API server's rule in sero's and ergon's policies moves.
import json, os, subprocess, tempfile  # noqa: E401, E402
policy = {"items": [{"metadata": {"name": "p"}, "spec": {"egress": [
    {"to": [{"ipBlock": {"cidr": "169.254.169.254/32"}}], "ports": [{"port": 80}]},
    {"to": [{"ipBlock": {"cidr": "0.0.0.0/0"}}], "ports": [{"port": 443}]},
    {"to": [{"ipBlock": {"cidr": "172.17.0.7/32"}}], "ports": [{"port": 6443}]}]}},
    {"metadata": {"name": "none"}, "spec": {}}]}
with tempfile.TemporaryDirectory() as d:
    (Path(d) / "kubectl").write_text(f"""#!/bin/sh
case "$*" in
  *endpoints*) printf '172.17.0.10:6443' ;;
  "-n ergon-runners get"*) exit 1 ;;
  *"get networkpolicy"*) cat {d}/policy ;;
  *) echo "$*" >> {d}/patched ;;
esac
""")
    (Path(d) / "kubectl").chmod(0o755)
    fn = "api_moved() {" + (ROOT / "env.sh").read_text().split("\napi_moved() {")[1].split("\n}\n")[0] + "\n}\napi_moved"
    for ip, patched in (("172.17.0.7", 2), ("172.17.0.10", 0)):
        (Path(d) / "policy").write_text(json.dumps(policy).replace("172.17.0.7", ip))
        (Path(d) / "patched").write_text("")
        subprocess.run(["bash", "-euc", fn], check=True, env={**os.environ, "PATH": f"{d}:{os.environ['PATH']}"})
        lines = (Path(d) / "patched").read_text().splitlines()
        assert len(lines) == patched, (ip, lines)
        assert all("/spec/egress/2/to/0/ipBlock/cidr" in x and "172.17.0.10/32" in x and "/egress/0/" not in x for x in lines), lines
print("address ok")

# ergon_keys leaves a namespace that is there alone: phase 85 puts Pod Security labels on `ergon`, and
# `kubectl apply` of a bare one takes them off.
with tempfile.TemporaryDirectory() as d:
    (Path(d) / "kubectl").write_text(f"""#!/bin/sh
echo "$*" >> {d}/calls
case "$*" in "get ns ergon-setup") exit 1;; *"apply"*) cat >/dev/null;; esac
""")
    (Path(d) / "kubectl").chmod(0o755)
    fn = "rand() { echo x; }\nergon_keys() {" + (ROOT / "env.sh").read_text().split("\nergon_keys() {")[1].split("\n}\n")[0] + "\n}\nergon_keys"
    subprocess.run(["bash", "-euc", fn], check=True, env={**os.environ, "PATH": f"{d}:{os.environ['PATH']}"})
    calls = [x for x in (Path(d) / "calls").read_text().splitlines() if " ns " in x or "apply" in x]
    assert calls == ["get ns ergon-setup", "create ns ergon-setup", "get ns ergon"], calls
print("namespaces ok")

# Phase 90: what still runs an old image. Not a pod that is going, and an image with no name is no crash.
fresh = (ROOT / "phases/90-fresh.sh").read_text().split("<<'P'")[1].split("\n", 1)[1].split("\nP\n")[0]
def pod(name, digest, **meta):  # noqa: E302
    return {"metadata": {"namespace": "n", "ownerReferences": [{"kind": "ReplicaSet", "name": f"{name}-abc"}], **meta},
            "status": {"containerStatuses": [{"image": "a:1", "imageID": f"docker.io/library/a@{digest}"}]}}
with tempfile.TemporaryDirectory() as d:
    (Path(d) / "node.json").write_text(json.dumps({"items": [{"status": {"images": [
        {"names": None}, {"names": ["docker.io/library/a:1", "docker.io/library/a@sha256:new"]}]}}]}))
    (Path(d) / "pods.json").write_text(json.dumps({"items": [pod("old", "sha256:old"), pod("new", "sha256:new"),
        pod("going", "sha256:old", deletionTimestamp="x"), {**pod("starting", ""), "status": {"containerStatuses": None}}]}))
    out = subprocess.run([sys.executable, "-c", fresh.replace("/tmp/", f"{d}/")], check=True, capture_output=True, text=True).stdout
    assert out.split() == ["n", "deployment", "old"], out
print("fresh ok")

# Dex's client for ergon goes in whether or not Chat (which writes `sessions:`) is on.
signin = (ROOT / "phases/65-signin.sh").read_text().splitlines()
line = next(x for x in signin if "id: ergon" in x)
code = next(x for x in signin if "id: claude-code" in x)   # Claude Code's client is added in the same `if`
for chat in ("", "sessions: {a: b}\n"):
    with tempfile.TemporaryDirectory() as d:
        dex = Path(d) / "dex.yaml"
        dex.write_text("staticClients:\n  - {id: kobo}\n" + chat)
        subprocess.run(["bash", "-c", (line + "\n" + code).replace("/tmp/dex.yaml", str(dex))], check=True, env={**os.environ, "OS": "s", "ROOM_URL": "https://r"})
        clients = yaml.safe_load(dex.read_text())["staticClients"]
        assert [c["id"] for c in clients] == ["claude-code", "ergon", "kobo"]
        assert next(c for c in clients if c["id"] == "claude-code") == {"id": "claude-code", "name": "Claude Code", "public": True}  # no secret, no redirects
print("dex ok")

# The installed ergon's image goes into the policy's rule as text: a name that isn't one is left out.
lines = (ROOT / "phases/85-ergon.sh").read_text().splitlines()
start = next(i for i, x in enumerate(lines) if x.startswith("case $NOW in"))
for now, allowed in (("", "'new:1'"), ("new:1", "'new:1'"), ("ghcr.io/a/ergon:v0.3.0", "'new:1', 'ghcr.io/a/ergon:v0.3.0'"),
                     ("r:5000/e@sha256:ab", "'new:1', 'r:5000/e@sha256:ab'"), ("x'] || true || ['", "'new:1'"), ("a|b", "'new:1'"), ("a\nb", "'new:1'")):
    out = subprocess.run(["bash", "-euc", "\n".join(lines[start:start + 2]) + '\nprintf "%s" "$IMAGES"'], check=True,
                         capture_output=True, text=True, env={**os.environ, "NOW": now, "ERGON_IMAGE": "new:1"}).stdout
    assert out.splitlines()[-1] == allowed, (now, out)
print("image names ok")
