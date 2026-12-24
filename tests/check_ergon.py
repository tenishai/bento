"""ergon's setup page: its routes, and rights that stop at ergon's namespaces."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "overlays/ergon"))
from routes import manifests  # noqa: E402


def routes(mode):
    return [(r, d["metadata"]["namespace"]) for d in manifests(mode, "tok") if d["kind"] == "IngressRoute" for r in d["spec"]["routes"]]


for mode in ("sign-in", "local"):
    top = {r["match"].split("&& ")[-1]: (r["priority"], ns) for r, ns in routes(mode)}
    setup, work = "(Path(`/work/setup`) || PathPrefix(`/work/setup/`))", "(Path(`/work`) || PathPrefix(`/work/`))"
    assert top[setup] == (200, "ergon-setup"), mode                       # the setup page always wins its own path
    assert {r["priority"] for r, _ in routes(mode) if r["match"].endswith(work)} == {50, 100}, mode   # ergon before it for the rest
    assert all(("Host(`127.0.0.1`)" in r["match"]) == (mode == "local") for r, _ in routes(mode)), mode
# ergon's token is added on one route: reading the page, on this machine.
assert "tok" not in str(manifests("sign-in", "tok"))
added = [r for r, _ in routes("local") if r.get("middlewares")]
assert len(added) == 1 and "Method(`GET`)" in added[0]["match"] and "Prefix" not in added[0]["match"] and "mcp" not in added[0]["match"]

docs = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/helper.yaml").read_text()) if d]
assert not [d for d in docs if d["kind"].startswith("Cluster")]
for d in docs:
    assert d["metadata"]["namespace"] in ("ergon-setup", "ergon", "ergon-runners"), d["metadata"]
    for rule in d.get("rules", []):
        assert "*" not in str(rule) and not {"escalate", "bind", "impersonate"} & set(rule["verbs"]), rule
fixed = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/cluster-scoped.yaml").read_text()) if d]
assert [d["kind"] for d in fixed] == ["Namespace", "Namespace", "ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"]
assert "containers[0].image in [@IMAGES@]" in str(fixed)
# The room's model is read by one account, by name; the way to sero is sero's lane for programs only.
model = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/model.yaml").read_text()) if d]
assert [d["rules"] for d in model if d["kind"] == "Role"] == [[{"apiGroups": [""], "resources": ["secrets"], "resourceNames": ["agentgateway-room"], "verbs": ["get"]}]]
lane = [d for d in yaml.safe_load_all((ROOT / "overlays/ergon/sero-lane.yaml").read_text()) if d]
assert [r["match"] for d in lane if d["kind"] == "IngressRoute" for r in d["spec"]["routes"]] == ["PathPrefix(`/api/service/`)"]
caller = next(c for c in yaml.safe_load((ROOT / "overlays/sero/config.yaml").read_text())["service_callers"] if c["name"] == "ergon-setup")
assert caller["namespaces"] == ["ergon"]
print("ergon's setup page: routes and rights are as they should be")
