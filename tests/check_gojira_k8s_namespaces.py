"""gojira-k8s with each agent in its own namespace, against a fake kubectl:
an agent never takes over a namespace it did not make, an agent moved out of the
shared namespace keeps its memory volume, including when a move was cut short, and an
agent is removed only when its folder is really gone."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["GK8S_NAMESPACE_PER_AGENT"] = "1"
sys.path.insert(0, str(Path(__file__).parents[1] / "gojira-k8s"))
import gojira_k8s as g  # noqa: E402


class Fake:
    """Answers the kubectl calls gojira-k8s makes from a small in-memory cluster."""

    def __init__(self, namespaces=None, pvcs=None, pvs=None):
        self.namespaces = namespaces or {}   # name -> labels
        self.pvcs = pvcs or {}               # (ns, name) -> spec
        self.pvs = pvs or {}                 # name -> {"spec": ..., "metadata": ...}
        self.calls = []

    def run(self, argv, input=None, **_):
        args = argv[1:]
        self.calls.append(args)
        ok = lambda out="": subprocess.CompletedProcess(argv, 0, out, "")  # noqa: E731
        missing = subprocess.CompletedProcess(argv, 1, "", "Error from server (NotFound): not found")
        ns = None
        if args[:1] == ["-n"]:
            ns, args = args[1], args[2:]
        verb = args[0]
        if verb == "get" and args[1] == "namespace":
            labels = self.namespaces.get(args[2])
            return missing if labels is None else ok(json.dumps({"metadata": {"labels": labels}}))
        if verb == "get" and args[1] == "pvc":
            spec = self.pvcs.get((ns, args[2]))
            return missing if spec is None else ok(json.dumps({"spec": spec}))
        if verb == "get" and args[1] == "pv":
            if len(args) > 2 and not args[2].startswith("-"):
                return ok(json.dumps(self.pvs[args[2]]))
            return ok(json.dumps({"items": list(self.pvs.values())}))
        if verb == "get" and args[1] == "secret":
            return missing
        if verb == "apply":
            doc = json.loads(input) if input.lstrip().startswith("{") else None
            if doc is None and "kind: Namespace" in input:
                name = input.split("name: ")[1].split()[0]
                self.namespaces.setdefault(name, {})[g.AGENT_LABEL] = input.split(f"{g.AGENT_LABEL}: ")[1].split()[0]
            return ok()
        if verb == "patch" and args[1] == "pv":
            pv = self.pvs[args[2]]
            if "--type=json" in args:
                for op in json.loads(args[args.index("-p") + 1]):
                    assert op["path"] == "/spec/claimRef", op
                    pv["spec"].pop("claimRef", None) if op["op"] == "remove" else pv["spec"].__setitem__("claimRef", op["value"])
            else:
                body = json.loads(args[args.index("-p") + 1])
                notes = pv["metadata"].setdefault("annotations", {})
                for k, v in body.get("metadata", {}).get("annotations", {}).items():
                    notes.pop(k, None) if v is None else notes.__setitem__(k, v)
                pv["spec"].update(body.get("spec", {}))
            return ok()
        if verb == "delete" and args[1] == "pvc":
            spec = self.pvcs.pop((ns, args[2]), None)
            # local-path's provisioner deletes the volume with its claim unless it is Retain.
            vol = self.pvs.get((spec or {}).get("volumeName"))
            if vol and vol["spec"].get("persistentVolumeReclaimPolicy", "Delete") == "Delete":
                del self.pvs[spec["volumeName"]]
            return ok()
        if verb == "create":
            doc = json.loads(input)
            meta = doc["metadata"]
            vol = self.pvs.get(doc["spec"]["volumeName"])
            if vol is None:
                return subprocess.CompletedProcess(argv, 1, "", "volume gone")
            ref = vol["spec"].get("claimRef") or {}
            # A volume reserved for, or bound to, another claim never binds this one.
            assert ref.get("namespace") == meta["namespace"] and ref.get("name") == meta["name"], (ref, meta)
            self.pvcs[(meta["namespace"], meta["name"])] = doc["spec"]
            return ok()
        return ok()  # deletes of deployments, waits


def with_fake(fake):
    g.subprocess.run = fake.run
    return fake


def verbs(fake):
    return [" ".join(c[:4]) for c in fake.calls]


real_run = subprocess.run

# 1. A namespace the box already has, not made for this agent, is refused before anything is applied.
for taken, labels in (("sero", {}), ("demo", {"team": "x"}), ("kobo", {})):
    fake = with_fake(Fake(namespaces={taken: labels}))
    try:
        g._prepare_namespace(taken)
    except ValueError as exc:
        assert "already exists" in str(exc), exc
    else:
        raise AssertionError(f"agent {taken} was let into namespace {taken}")
    assert not any(c[0] in ("apply", "delete", "create", "patch") for c in fake.calls), fake.calls

# 2. The agent's own namespace from an earlier deploy is fine.
fake = with_fake(Fake(namespaces={"onigiri": {g.AGENT_LABEL: "onigiri"}}))
g._prepare_namespace("onigiri")

# 3. Moving out of the shared namespace keeps the memory volume and gives it back its policy.
claim = "agent-onigiri-techne"
pv = {"metadata": {"name": "pv-1"}, "spec": {"persistentVolumeReclaimPolicy": "Delete", "storageClassName": "local-path",
                                             "capacity": {"storage": "1Gi"}, "accessModes": ["ReadWriteOnce"],
                                             "claimRef": {"namespace": "kobo", "name": claim}}}
fake = with_fake(Fake(pvcs={("kobo", claim): {"volumeName": "pv-1", "accessModes": ["ReadWriteOnce"],
                                               "resources": {"requests": {"storage": "1Gi"}}}},
                      pvs={"pv-1": pv}))
g._prepare_namespace("onigiri")
assert "pv-1" in fake.pvs, "the memory volume was deleted with its old claim"
assert fake.pvcs.get(("onigiri", claim), {}).get("volumeName") == "pv-1", fake.pvcs
assert ("kobo", claim) not in fake.pvcs
assert pv["spec"]["persistentVolumeReclaimPolicy"] == "Delete", pv
assert not pv["metadata"].get("annotations"), pv["metadata"]
order = verbs(fake)
retain = next(i for i, c in enumerate(fake.calls) if c[:2] == ["patch", "pv"])
release = next(i for i, c in enumerate(fake.calls) if c[2:4] == ["delete", "pvc"])
made = next(i for i, c in enumerate(fake.calls) if c[0] == "create")
assert retain < release < made, order
# The shared namespace's remaining objects are deleted only after the claim moved.
sweep = next(i for i, c in enumerate(fake.calls) if c[2:3] == ["delete"] and g.KINDS in c)
assert made < sweep, order

# 4. A move cut short after the old claim was released finishes from the mark on the volume.
pv = {"metadata": {"name": "pv-2", "annotations": {g.MOVING: f"onigiri/{claim}", g.RECLAIM: "Delete"}},
      "spec": {"persistentVolumeReclaimPolicy": "Retain", "storageClassName": "local-path",
               "capacity": {"storage": "1Gi"}, "accessModes": ["ReadWriteOnce"],
               "claimRef": {"namespace": "kobo", "name": claim}}}
fake = with_fake(Fake(namespaces={"onigiri": {g.AGENT_LABEL: "onigiri"}}, pvs={"pv-2": pv}))
g._prepare_namespace("onigiri")
assert "pv-2" in fake.pvs, "the memory volume was lost on resume"
assert fake.pvcs.get(("onigiri", claim), {}).get("volumeName") == "pv-2", fake.pvcs
assert pv["spec"]["persistentVolumeReclaimPolicy"] == "Delete" and not pv["metadata"]["annotations"], pv

# 5. Nothing to move: no claim in the shared namespace and no marked volume.
fake = with_fake(Fake(namespaces={"onigiri": {g.AGENT_LABEL: "onigiri"}}))
g._prepare_namespace("onigiri")
assert not any(c[0] == "create" or c[:2] == ["patch", "pv"] for c in fake.calls), fake.calls

# 6. Agents whose folder is gone. A missing or unreadable folder must never read as "all deleted".
class Deployed:
    """A cluster running these agents, each in its own namespace; records the namespaces deleted."""

    def __init__(self, *names):
        self.names, self.deleted = list(names), []

    def run(self, argv, **_):
        if argv[1:3] == ["delete", "namespace"]:
            name = argv[argv.index("-l") + 1].split("=")[1]
            self.deleted.append(name)
            self.names.remove(name)
            return subprocess.CompletedProcess(argv, 0, "deleted", "")
        assert argv[1:3] == ["get", "deployment"], argv
        return subprocess.CompletedProcess(argv, 0, "".join(f"{n} {n}\n" for n in self.names), "")


def box(*names, seen=True):
    """A folder and a cluster holding these agents, as gojira-k8s sees them after its first pass."""
    root = Path(tempfile.mkdtemp())
    for n in names:
        (root / "agents" / n / "bundle").mkdir(parents=True)
        (root / "agents" / n / "bundle" / "agent.yaml").write_text("{}")
    g.CFG["rooms_root"] = str(root)
    g._seen.clear(); g._missed.clear(); g._said[0] = ""
    cluster = with_fake(Deployed(*names))
    if seen:
        assert g.reconcile() == [] and not cluster.deleted
    return root, cluster


def passes(n):
    return [name for _ in range(n) for name in g.reconcile()]


assert g.GONE_PASSES == 3
warned = []
g.log.warning = lambda msg, *a: warned.append(msg % a)

# One agent deleted while another stays: removed, but only once enough passes agree.
root, cluster = box("onigiri", "demo")
shutil.rmtree(root / "agents" / "demo")
assert passes(g.GONE_PASSES - 1) == [] and passes(1) == ["demo"], cluster.deleted
assert cluster.deleted == ["demo"] and passes(5) == []

# A folder that comes back in between starts the count again.
root, cluster = box("onigiri", "demo")
(root / "agents" / "demo").rename(root / "aside")
passes(g.GONE_PASSES - 1)
(root / "aside").rename(root / "agents" / "demo")
passes(1)
(root / "agents" / "demo").rename(root / "aside")
assert passes(g.GONE_PASSES - 1) == [] and not cluster.deleted

# The whole folder gone, emptied, or unreadable while running: nothing is removed, ever.
for lose in ("agents", "contents", "root"):
    root, cluster = box("onigiri", "demo")
    if lose == "contents":
        for n in ("onigiri", "demo"):
            shutil.rmtree(root / "agents" / n)
    else:
        shutil.rmtree(root / "agents" if lose == "agents" else root)
    assert passes(10) == [] and not cluster.deleted, lose
    # An agent made in the empty folder doesn't make the others look deleted.
    (root / "agents" / "new" / "bundle").mkdir(parents=True)
    (root / "agents" / "new" / "bundle" / "agent.yaml").write_text("{}")
    cluster.names.append("new")
    assert passes(10) == [] and not cluster.deleted, lose
root, cluster = box("onigiri", "demo")
real_stat = g.os.stat
def broken(path, *a, **kw):  # noqa: E302
    if "demo" in str(path):
        raise OSError(5, "Input/output error")
    return real_stat(path, *a, **kw)
g.os.stat = broken
try:
    assert passes(10) == [] and not cluster.deleted
finally:
    g.os.stat = real_stat

# The folder can't be listed, though a file in it can: one agent's file looks gone, and it stays.
root, cluster = box("onigiri", "demo")
shutil.rmtree(root / "agents" / "demo")
real_listdir, warned[:] = g.os.listdir, []
def refuse(path):  # noqa: E302
    raise PermissionError(13, "Permission denied")
g.os.listdir = refuse
try:
    assert passes(10) == [] and not cluster.deleted
finally:
    g.os.listdir = real_listdir
assert len(warned) == 1 and "PermissionError" in warned[0], warned  # said why, once

# A box started on an old volume without its /config: kobo starts empty, bento makes onigiri again,
# and the other agents' folders were never read by this process (issue 47).
root, cluster = box("onigiri", seen=False)
cluster.names += ["demo", "helper"]
warned[:] = []
assert passes(10) == [] and not cluster.deleted
assert len(warned) == 1 and "not removing demo, helper" in warned[0], warned

# A new box, before kobo made the folder: no agents, so no warning either.
root, cluster = box(seen=False)
warned[:] = []
assert passes(2) == [] and not warned

# kobo's own delete still works at once, the last agent included.
root, cluster = box("onigiri")
shutil.rmtree(root / "agents" / "onigiri")
assert g.remove("onigiri")["removed"] and cluster.deleted == ["onigiri"]

g.subprocess.run = real_run
print("namespaces ok")
