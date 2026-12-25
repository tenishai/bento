"""gojira's `kubernetes` target, prototype.

Renders an app's manifests with gojira's own generator (the same `render()` the GKE
target uses), keeps only the Kubernetes files, adds what gojira leaves to the app or
to CI on GKE, and applies them to the cluster it runs in. No setup PR, no Actions, no
registry, no cloud identity.

Front door: kobo's folder-delivery hook. kobo POSTs {"name", "path"} to
`directory_reload_url` once it has composed an agent into its folder.
"""
import json
import logging
import os
import stat
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml
from gojira.config import ObserveClusterConfig, ObserveConfig
from gojira.generator import EnvSpec, GeneratorSpec, contract_fingerprint, render
from gojira.steps import OBSERVE_SUMMARY_PREFIX, observe_job, observe_job_name

log = logging.getLogger("gojira-k8s")

CFG = {
    "namespace": os.environ.get("GK8S_NAMESPACE", "kobo"),            # where kobo's folder PVC lives
    # Each agent in a namespace named after it, as gojira's GKE target and kobo expect
    # (kobo delivers an agent's Secrets to namespace <name> and restarts it there). The
    # bundle then cannot come from kobo's PVC, which is in kobo's namespace: it is mounted
    # from the node, at <rooms_hostpath>/agents/<name>/bundle. One node, so one path.
    "per_agent_namespace": os.environ.get("GK8S_NAMESPACE_PER_AGENT") == "1",
    "rooms_hostpath": os.environ.get("GK8S_ROOMS_HOSTPATH", ""),
    # A tool gateway that knows an agent by its own service-account token: with an audience
    # named here, every agent's pod gets such a token as a file the kubelet keeps fresh, at
    # /var/run/secrets/tool-gateway/token (where kobo's bundle tells the runtime to read it).
    "tool_gateway_audience": os.environ.get("GK8S_TOOL_GATEWAY_AUDIENCE", ""),
    "rooms_pvc": os.environ.get("GK8S_ROOMS_PVC", "kobo-data"),
    "rooms_root": os.environ.get("GK8S_ROOMS_ROOT", "/data"),         # kobo's mount of that PVC
    "runtime_image": os.environ.get("GK8S_RUNTIME_IMAGE", "docker.io/library/daedalus-runtime:bento"),
    "memory_size": os.environ.get("GK8S_MEMORY_SIZE", "1Gi"),
    "env": json.loads(os.environ.get("GK8S_AGENT_ENV", "{}")),        # e.g. the model endpoint
    "secrets": json.loads(os.environ.get("GK8S_AGENT_SECRETS", "[]")),  # Secrets read as env, e.g. the model key
    "ingress_namespaces": json.loads(os.environ.get("GK8S_INGRESS_NAMESPACES", '["cabal", "kobo"]')),
    "dry_run": os.environ.get("GK8S_DRY_RUN") == "1",
    # gojira's GKE target runs `noto observe` as a Job after each deploy; so does this one.
    "observe_image": os.environ.get("GK8S_OBSERVE_IMAGE", ""),
    "observe_namespace": os.environ.get("GK8S_OBSERVE_NAMESPACE", "noto"),
}

# gojira's EnvSpec carries GKE fields that only the generated CI workflow reads.
AGENT_LABEL = "gojira.dev/agent"
KINDS = "deployment,service,serviceaccount,networkpolicy,persistentvolumeclaim"
# noto accepts only dev, qa or prod as an environment name.
ENV_NAME = os.environ.get("GK8S_ENV", "dev")
_NO_CLOUD = dict(project="-", location="-", gke_cluster="-", ar_repo="-", wif_provider="-", gsa_email="-")


def ns_of(name: str) -> str:
    return name if CFG["per_agent_namespace"] else CFG["namespace"]


def app_of(name: str) -> str:
    """The Deployment and Service name. In its own namespace an agent is `<name>`, which
    is what kobo restarts and reads health from; in the shared one it keeps `agent-<name>`."""
    return name if CFG["per_agent_namespace"] else f"agent-{name}"


def contract_of(folder: Path) -> dict:
    """What kobo wrote in the agent's gojira.yaml, the same file a repository agent
    carries: its env and the Secrets its pod reads. Empty when there is none."""
    f = folder / "gojira.yaml"
    if not f.is_file():
        return {}
    try:
        data = yaml.safe_load(f.read_text()) or {}
    except yaml.YAMLError:
        log.warning("%s is not valid YAML; deploying without it", f)
        return {}
    return data if isinstance(data, dict) else {}


def _names(value) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else []


def agent_spec(name: str, contract: dict | None = None) -> GeneratorSpec:
    contract = contract or {}
    own_env = contract.get("env") if isinstance(contract.get("env"), dict) else {}
    env = EnvSpec(name=ENV_NAME, namespace=ns_of(name), cluster_name="kubernetes", **_NO_CLOUD)
    return GeneratorSpec(
        app=app_of(name), repo_full_name=f"local/{name}", workload_class="agent",
        environments=[env], service_account=f"agent-{name}",
        published_image=CFG["runtime_image"],
        # The box's settings win on their own names: they are how every agent reaches its model.
        env_vars={**{str(k): str(v) for k, v in own_env.items()}, **CFG["env"]},
        secrets_from=_names(contract.get("secrets_from")),
        secrets_from_optional=list(dict.fromkeys(CFG["secrets"] + _names(contract.get("secrets_from_optional")))),
        bundle_image="kobo-folder",                     # replaced by the folder mount below
        data_mount={"pvc": f"agent-{name}-techne", "path": "/techne"},
    )


def build(name: str, bundle_subpath: str, out: Path, contract: dict | None = None) -> Path:
    files = render(agent_spec(name, contract))
    for path, text in files.items():
        # The GKE target's CI workflow and Google Managed Prometheus objects have no
        # meaning off GKE.
        if path.startswith(".github/"):
            continue
        p = out / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    base = out / "k8s/base"
    kust = yaml.safe_load((base / "kustomization.yaml").read_text())
    kust["resources"] = [r for r in kust["resources"] if r not in ("podmonitoring.yaml", "rules.yaml")]
    (base / "podmonitoring.yaml").unlink(missing_ok=True)
    (base / "rules.yaml").unlink(missing_ok=True)
    app = app_of(name)
    account = f"agent-{name}"
    extra = {
        # On GKE the app ships these (app-authored resources); here the target makes them.
        "serviceaccount.yaml": {"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": account}},
        "pvc.yaml": {"apiVersion": "v1", "kind": "PersistentVolumeClaim", "metadata": {"name": f"{account}-techne"},
                     "spec": {"accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": CFG["memory_size"]}}}},
        # only the switchboard and the room may reach an agent's A2A port.
        "networkpolicy.yaml": {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "metadata": {"name": app},
                               "spec": {"podSelector": {"matchLabels": {"app.kubernetes.io/name": app}},
                                        "policyTypes": ["Ingress"],
                                        "ingress": [{"from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": ns}}}
                                                              for ns in CFG["ingress_namespaces"]],
                                                     "ports": [{"protocol": "TCP", "port": 8080}]}]}},
    }
    for fname, doc in extra.items():
        (base / fname).write_text(yaml.safe_dump(doc))
        kust["resources"].append(fname)
    (base / "kustomization.yaml").write_text(yaml.safe_dump(kust))
    ov = out / f"k8s/overlays/{ENV_NAME}"
    okust = yaml.safe_load((ov / "kustomization.yaml").read_text())
    img, _, tag = CFG["runtime_image"].rpartition(":")
    okust["images"] = [{"name": "gojira-app", "newName": img, "newTag": tag}]
    # Every object carries the agent's name, so the reconcile loop can find what to remove.
    okust.setdefault("labels", []).append({"pairs": {AGENT_LABEL: name}})
    # The bundle comes from kobo's folder, not an image volume.
    if CFG["per_agent_namespace"]:
        ops = [{"op": "replace", "path": "/spec/template/spec/volumes/0",
                "value": {"name": "bundle", "hostPath": {"path": f"{CFG['rooms_hostpath'].rstrip('/')}/{bundle_subpath}",
                                                         "type": "Directory"}}}]
    else:
        ops = [{"op": "replace", "path": "/spec/template/spec/volumes/0",
                "value": {"name": "bundle", "persistentVolumeClaim": {"claimName": CFG["rooms_pvc"], "readOnly": True}}},
               {"op": "add", "path": "/spec/template/spec/containers/0/volumeMounts/0/subPath", "value": bundle_subpath}]
    ops.append({"op": "add", "path": "/spec/template/spec/containers/0/imagePullPolicy", "value": "IfNotPresent"})
    if CFG["tool_gateway_audience"]:
        ops.append({"op": "add", "path": "/spec/template/spec/volumes/-",
                    "value": {"name": "tool-gateway-token", "projected": {"sources": [{"serviceAccountToken": {
                        "audience": CFG["tool_gateway_audience"], "expirationSeconds": 3600, "path": "token"}}]}}})
        ops.append({"op": "add", "path": "/spec/template/spec/containers/0/volumeMounts/-",
                    "value": {"name": "tool-gateway-token", "mountPath": "/var/run/secrets/tool-gateway", "readOnly": True}})
    okust["patches"] = [{"target": {"kind": "Deployment", "name": app}, "patch": yaml.safe_dump(ops)}]
    (ov / "kustomization.yaml").write_text(yaml.safe_dump(okust))
    return ov


def observe(name: str, contract: str) -> None:
    """The same Job gojira's ObserveApp step applies on GKE, built by gojira's own code."""
    cfg = ObserveConfig(job_image=CFG["observe_image"], clusters={"kubernetes": ObserveClusterConfig(namespace=CFG["observe_namespace"])})
    job_name = observe_job_name(app_of(name), ENV_NAME, int(time.time()))
    job = observe_job(job_name, cfg.clusters["kubernetes"], cfg, contract, contract_fingerprint(contract), ENV_NAME)
    ns = CFG["observe_namespace"]
    r = subprocess.run(["kubectl", "apply", "-f", "-"], input=yaml.safe_dump(job), capture_output=True, text=True)
    if r.returncode:
        log.error("observe %s: job not created: %s", name, r.stderr.strip()); return
    subprocess.run(["kubectl", "-n", ns, "wait", "--for=condition=complete", f"job/{job_name}",
                    f"--timeout={cfg.active_deadline_seconds + 60}s"], capture_output=True, text=True)
    logs = subprocess.run(["kubectl", "-n", ns, "logs", f"job/{job_name}"], capture_output=True, text=True).stdout
    summary = next((l[len(OBSERVE_SUMMARY_PREFIX):] for l in reversed(logs.splitlines()) if l.startswith(OBSERVE_SUMMARY_PREFIX)), "")
    log.info("observe %s: %s", name, summary.strip() or f"{job_name}: no summary line")


def _kubectl(*args: str, input: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["kubectl", *args], input=input, capture_output=True, text=True)


def _must(r: subprocess.CompletedProcess, what: str) -> subprocess.CompletedProcess:
    if r.returncode:
        raise RuntimeError(f"{what}: {r.stderr.strip()}")
    return r


def _claim_namespace(name: str) -> None:
    """Refuse a namespace this target did not make for this agent. An agent named after
    one of the box's own namespaces (sero, bab, kobo, demo and the like) would otherwise label it
    as the agent's, replace the service of the same name in it, and take the whole
    namespace with it when the agent is destroyed."""
    ns = ns_of(name)
    got = _kubectl("get", "namespace", ns, "-o", "json")
    if got.returncode:
        if "NotFound" in got.stderr:
            return
        raise RuntimeError(f"could not read namespace {ns}: {got.stderr.strip()}")
    labels = json.loads(got.stdout).get("metadata", {}).get("labels") or {}
    if labels.get(AGENT_LABEL) != name:
        raise ValueError(f"namespace {ns} already exists and is not agent {name}'s: give the agent another name")


MOVING = "gojira.dev/memory-moving-to"     # on a volume while its claim moves namespace
RECLAIM = "gojira.dev/memory-reclaim"      # the volume's reclaim policy before the move


def _move_memory(name: str) -> None:
    """An agent first deployed in the shared namespace keeps its memory when it moves to its
    own: the volume behind agent-<name>-techne is kept (reclaim policy Retain), its old claim
    released, and a claim of the same name made for it in the agent's namespace. Each step
    can be repeated, and the volume is marked while it moves, so a move cut short finishes
    on the next deploy instead of leaving the memory behind."""
    shared, ns, claim = CFG["namespace"], ns_of(name), f"agent-{name}-techne"
    if ns == shared:
        return
    target = f"{ns}/{claim}"
    pv = ""
    old = _kubectl("-n", shared, "get", "pvc", claim, "-o", "json")
    if not old.returncode:
        pv = json.loads(old.stdout).get("spec", {}).get("volumeName") or ""
    if not pv:  # a move cut short: the volume carries the mark
        pvs = json.loads(_must(_kubectl("get", "pv", "-o", "json"), "list volumes").stdout).get("items", [])
        pv = next((v["metadata"]["name"] for v in pvs
                   if (v["metadata"].get("annotations") or {}).get(MOVING) == target), "")
    if not pv:
        return  # nothing to move: never bound, or already moved
    vol = json.loads(_must(_kubectl("get", "pv", pv, "-o", "json"), f"read volume {pv}").stdout)
    notes = vol["metadata"].get("annotations") or {}
    policy = notes.get(RECLAIM) or vol["spec"].get("persistentVolumeReclaimPolicy", "Delete")
    log.info("moving agent %s's memory (volume %s) to %s", name, pv, target)
    _must(_kubectl("patch", "pv", pv, "-p", json.dumps({
        "metadata": {"annotations": {MOVING: target, RECLAIM: policy}},
        "spec": {"persistentVolumeReclaimPolicy": "Retain"}})), f"keep volume {pv}")
    # The old pod must let go of the volume before its claim can be deleted.
    _must(_kubectl("-n", shared, "delete", "deployment", "-l", f"{AGENT_LABEL}={name}",
                   "--wait=true", "--timeout=120s"), f"stop agent {name} in {shared}")
    _must(_kubectl("-n", shared, "delete", "pvc", claim, "--ignore-not-found", "--wait=true",
                   "--timeout=120s"), f"release claim {claim} in {shared}")
    # Point the volume at the new claim rather than freeing it: a free volume could be bound
    # by any other pending claim of the same class before the new claim exists.
    ref = vol["spec"].get("claimRef") or {}
    if ref.get("namespace") != ns:
        reserve = [{"op": "add", "path": "/spec/claimRef", "value": {"namespace": ns, "name": claim}}]
        _must(_kubectl("patch", "pv", pv, "--type=json", "-p", json.dumps(reserve)),
              f"reserve volume {pv} for {target}")
    if _kubectl("-n", ns, "get", "pvc", claim).returncode:
        spec = json.loads(old.stdout)["spec"] if not old.returncode else {}
        new = {"apiVersion": "v1", "kind": "PersistentVolumeClaim",
               "metadata": {"name": claim, "namespace": ns, "labels": {AGENT_LABEL: name}},
               "spec": {"accessModes": spec.get("accessModes") or vol["spec"].get("accessModes") or ["ReadWriteOnce"],
                        "resources": spec.get("resources") or {"requests": {"storage": vol["spec"]["capacity"]["storage"]}},
                        "storageClassName": vol["spec"].get("storageClassName", ""), "volumeName": pv}}
        # create, not apply: the rendered claim applied after this has no volumeName, and
        # apply leaves alone what it did not set.
        _must(_kubectl("create", "-f", "-", input=json.dumps(new)), f"claim volume {pv} in {ns}")
    _must(_kubectl("-n", ns, "wait", "--for=jsonpath={.status.phase}=Bound", f"pvc/{claim}", "--timeout=60s"),
          f"bind claim {claim} in {ns}")
    _must(_kubectl("patch", "pv", pv, "-p", json.dumps({
        "metadata": {"annotations": {MOVING: None, RECLAIM: None}},
        "spec": {"persistentVolumeReclaimPolicy": policy}})), f"restore volume {pv}")
    log.info("agent %s's memory is in %s", name, target)


def _prepare_namespace(name: str) -> None:
    """The agent's own namespace, labelled as this target's, holding a copy of every
    Secret all agents read (the model key): a pod reads Secrets only from its own
    namespace. An agent deployed into the shared namespace before this is moved out of it,
    memory included."""
    _claim_namespace(name)
    ns = ns_of(name)
    doc = {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": ns, "labels": {AGENT_LABEL: name}}}
    r = subprocess.run(["kubectl", "apply", "-f", "-"], input=yaml.safe_dump(doc), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    for secret in CFG["secrets"]:
        got = subprocess.run(["kubectl", "-n", CFG["namespace"], "get", "secret", secret, "-o", "json"],
                             capture_output=True, text=True)
        if got.returncode:
            continue  # optional by contract: an agent starts without it
        src = json.loads(got.stdout)
        copy = {"apiVersion": "v1", "kind": "Secret", "type": src.get("type", "Opaque"),
                "metadata": {"name": secret, "namespace": ns, "labels": {AGENT_LABEL: name}}, "data": src.get("data", {})}
        r = subprocess.run(["kubectl", "apply", "-f", "-"], input=json.dumps(copy), capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"could not copy Secret {secret} into {ns}")
    _move_memory(name)
    subprocess.run(["kubectl", "-n", CFG["namespace"], "delete", KINDS, "-l", f"{AGENT_LABEL}={name}", "--wait=false"],
                   capture_output=True, text=True)


def _agents() -> list[tuple[str, str]]:
    """(agent, namespace) for every agent this target deployed."""
    out = subprocess.run(["kubectl", "get", "deployment", "-A", "-l", AGENT_LABEL, "-o",
                          "jsonpath={range .items[*]}{.metadata.labels.gojira\\.dev/agent} {.metadata.namespace}{\"\\n\"}{end}"],
                         capture_output=True, text=True, check=True).stdout
    return [tuple(line.split()) for line in out.splitlines() if len(line.split()) == 2]


def deploy(name: str, path: str) -> dict:
    root = Path(CFG["rooms_root"]).resolve()
    folder = Path(path).resolve()
    if root not in folder.parents or not (folder / "bundle" / "agent.yaml").is_file():
        raise ValueError(f"{path} is not an agent folder under {root}")
    sub = str((folder / "bundle").relative_to(root))
    ns = ns_of(name)
    with tempfile.TemporaryDirectory() as tmp:
        ov = build(name, sub, Path(tmp), contract_of(folder))
        rendered = subprocess.run(["kubectl", "kustomize", str(ov)], capture_output=True, text=True, check=True).stdout
        if CFG["dry_run"]:
            return {"name": name, "rendered": rendered}
        if CFG["per_agent_namespace"]:
            _prepare_namespace(name)
        r = subprocess.run(["kubectl", "apply", "-f", "-"], input=rendered, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr.strip())
        # A changed bundle under an unchanged spec still needs a restart to load.
        subprocess.run(["kubectl", "-n", ns, "rollout", "restart", f"deployment/{app_of(name)}"],
                       capture_output=True, text=True)
        contract = (Path(tmp) / "gojira.yaml").read_text()
    if CFG["observe_image"]:
        # Off the request path: kobo's hook waits 30 s, an observe takes longer.
        threading.Thread(target=observe, args=(name, contract), daemon=True).start()
    log.info("deployed agent %s from %s", name, sub)
    return {"name": name, "applied": r.stdout.strip().splitlines()}


def remove(name: str) -> dict:
    """kobo's destroy hook: take down what ran agent `name` and answer once it is gone,
    so a create under the same name starts clean (no old memory, no old Secrets)."""
    ns = ns_of(name)
    if ns == name and ns != CFG["namespace"]:
        r = subprocess.run(["kubectl", "delete", "namespace", "-l", f"{AGENT_LABEL}={name}", "--wait=true",
                            "--timeout=150s"], capture_output=True, text=True)
    else:
        r = subprocess.run(["kubectl", "-n", ns, "delete", KINDS, "-l", f"{AGENT_LABEL}={name}", "--wait=true",
                            "--timeout=150s"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    log.info("removed agent %s on request: %s", name, r.stdout.strip().replace("\n", "; ") or "nothing there")
    return {"name": name, "removed": r.stdout.strip().splitlines()}


#: How many passes in a row must find an agent's folder gone before the agent is removed.
GONE_PASSES = 3
_seen: set[str] = set()      # agents whose folder this process has read
_missed: dict[str, int] = {}  # agent -> passes in a row its folder was gone
_said: list[str] = [""]      # the last reason for keeping an agent, so it is logged once


def _has_folder(name: str) -> bool:
    """Whether the agent's folder is there. Raises OSError when that can't be told (an unreadable
    or broken mount), which is not the same as gone."""
    try:
        return stat.S_ISREG(os.stat(Path(CFG["rooms_root"]) / "agents" / name / "bundle" / "agent.yaml").st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _gone() -> list[tuple[str, str]]:
    """The deployed agents that really look deleted. Removing one takes its memory with it, and a
    missing /config folder looks just like every agent deleted at once (issue 53). kobo's
    destroy calls /remove, so this only catches what that missed, and it can afford to wait:
    an agent counts only if this process once read its folder, another agent it read is still
    there, and GONE_PASSES passes in a row found it gone."""
    agents = _agents()
    if not agents:
        return []  # a new box: kobo hasn't made the folder yet
    try:
        os.listdir(Path(CFG["rooms_root"]) / "agents")
        there = {n for n, _ in agents if _has_folder(n)}
    except OSError as exc:
        _forget()
        return _keep(f"removing nothing: the agents' folder can't be read ({exc.__class__.__name__})")
    _seen.update(there)
    lost = {n for n, _ in agents} - there
    for n in [n for n in _missed if n not in lost]:
        del _missed[n]
    if not lost:
        _said[0] = ""
        return []
    if not there:
        _forget()
        return _keep(f"removing nothing: no agent has a folder any more ({', '.join(sorted(lost))})")
    if unknown := lost - _seen:
        _keep(f"not removing {', '.join(sorted(unknown))}: no folder, and none read since this started")
    for n in sorted(lost & _seen):
        _missed[n] = _missed.get(n, 0) + 1
        if _missed[n] == 1:
            log.info("agent %s's folder is gone; removing the agent if %d passes in a row agree", n, GONE_PASSES)
    return [(n, ns) for n, ns in agents if _missed.get(n, 0) >= GONE_PASSES]


def _forget() -> None:
    """The folder went away whole: what was read before proves nothing about what comes back."""
    _seen.clear()
    _missed.clear()


def _keep(why: str) -> list[tuple[str, str]]:
    if why != _said[0]:
        log.warning("%s. Check kobo's agents folder (kobo/agents in the folder mounted at /config, if there is one); "
                    "to remove an agent, delete it in kobo", why)
        _said[0] = why
    return []


def reconcile() -> list[str]:
    """Remove every agent this target deployed whose folder is gone, memory included, for a
    destroy whose /remove call never arrived."""
    gone = _gone()
    for name, ns in gone:
        if ns == name and ns != CFG["namespace"]:
            # Its own namespace, which this target made and labelled: remove it whole.
            r = subprocess.run(["kubectl", "delete", "namespace", "-l", f"{AGENT_LABEL}={name}", "--wait=false"],
                               capture_output=True, text=True)
        else:
            r = subprocess.run(["kubectl", "-n", ns, "delete", KINDS, "-l", f"{AGENT_LABEL}={name}",
                                "--wait=false"], capture_output=True, text=True)
        log.info("removed agent %s (folder gone): %s", name, (r.stdout or r.stderr).strip().replace("\n", "; "))
    return [n for n, _ in gone]


def redeploy_all() -> None:
    """Render every agent again with this pod's settings, so a changed model endpoint or
    Secret list reaches agents deployed before it. Runs once at startup."""
    for name in sorted({n for n, _ in _agents()}):
        folder = Path(CFG["rooms_root"]) / "agents" / name
        if not (folder / "bundle" / "agent.yaml").is_file():
            continue  # deleted, or its folder isn't mounted: reconcile decides
        try:
            deploy(name, str(folder))
        except Exception:
            log.exception("redeploy of %s failed", name)


def reconcile_forever(every: int) -> None:
    while True:
        try:
            reconcile()
        except Exception:
            log.exception("reconcile failed")
        time.sleep(every)


class Hook(BaseHTTPRequestHandler):
    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        self._send(200, {"ok": True}) if self.path == "/healthz" else self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path not in ("/reload", "/remove"):
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/remove":
                return self._send(200, remove(body["name"]))
            self._send(200, deploy(body["name"], body["path"]))
        except (KeyError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:  # report, don't hide: kobo retries a non-2xx
            log.exception("deploy failed")
            self._send(502, {"error": str(exc)})


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG if os.environ.get("GK8S_DEBUG") else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not CFG["dry_run"]:
        threading.Thread(target=redeploy_all, daemon=True).start()
    threading.Thread(target=reconcile_forever, args=(int(os.environ.get("GK8S_RECONCILE_SECONDS", "30")),),
                     daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Hook).serve_forever()
