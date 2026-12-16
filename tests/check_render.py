"""The pinned gojira still generates what gojira-k8s expects: build one agent's manifests and its observe Job."""
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parents[1] / "gojira-k8s"))
import gojira_k8s as g  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    overlay = g.build("onigiri", "agents/onigiri/bundle", Path(tmp))
    base = overlay.parents[1] / "base"
    kust = yaml.safe_load((base / "kustomization.yaml").read_text())
    missing = [r for r in kust["resources"] if not (base / r).is_file()]
    assert not missing, f"kustomization names files that were not written: {missing}"
    pod = yaml.safe_load((base / "deployment.yaml").read_text())["spec"]["template"]["spec"]
    # The overlay's patch addresses both of these by position.
    assert pod["volumes"][0]["name"] == "bundle", pod["volumes"]
    assert pod["containers"][0]["volumeMounts"][0]["name"] == "bundle", pod["containers"][0]["volumeMounts"]
    contract = (Path(tmp) / "gojira.yaml").read_text()

cluster = g.ObserveClusterConfig(namespace="observe")
cfg = g.ObserveConfig(job_image="example/observe:1", clusters={"kubernetes": cluster})
job = g.observe_job(g.observe_job_name("agent-onigiri", g.ENV_NAME, 1), cluster, cfg, contract, g.contract_fingerprint(contract), g.ENV_NAME)
assert job["kind"] == "Job", job
print("render ok")
