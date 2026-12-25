"""An install step must stop when Kubernetes or helm refuses its change: a hidden failure leaves the old
version running and the install looking fine (issue 59)."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
PHASES = sorted(p for p in (ROOT / "phases").glob("*.sh") if not p.name.startswith("99-"))  # 99 only reports
CHANGES = re.compile(r"\b(kubectl\b[^|;&]*\bapply\b|applied\b|helm upgrade\b)")


def problems(name, text):
    """Lines of a phase that go on after a refused change."""
    out = [] if re.search(r"^(\. \S+; )?set -e", text, re.M) else [f"{name}: runs without set -e"]
    text = re.sub(r"\\\n\s*", " ", text)
    for line in text.splitlines():
        if line.lstrip().startswith("#") or "--dry-run=server" in line:  # a dry run changes nothing
            continue
        for m in CHANGES.finditer(line):
            rest = re.split(r";|\)\"", line[m.end():])[0]
            # `|| exit`, `|| return` and `|| { echo why; exit 1; }` stop; a pipe, `&&` and `|| true` don't.
            if re.search(r"(?<!\|)\|(?!\|)|&&|\|\|(?!\s*(exit|return|\{ ))", rest):
                out.append(f"{name}: {line.strip()[:140]}")
    return out


def applied(kubectl):
    """env.sh's `applied`, in a phase's own shell, with a kubectl that does `kubectl`."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "kubectl").write_text(f"#!/bin/sh\n{kubectl}\n")
        (Path(d) / "kubectl").chmod(0o755)
        script = f". {ROOT}/env.sh; PATH={d}:$PATH; set -eu\necho x | applied -f -\necho went on"
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={**os.environ})


bad = [x for p in PHASES for x in problems(p.name, p.read_text())]
assert not bad, "\n".join(["these go on after a refused change:", *bad])
for line in ("kubectl apply -k k8s | grep -v unchanged || true", "helm upgrade --install x y >/dev/null && echo done",
             "kubectl -n a apply -f - || true", "cat <<Y | applied -f - || true", "kubectl create ns a -o yaml | kubectl apply -f - | cat"):
    assert problems("t", f"set -eu\n{line}\n"), f"not noticed: {line}"
for line in ("applied -k k8s", "kubectl create ns a -o yaml | kubectl apply -f - >/dev/null", "helm upgrade x \\\n  y >/dev/null; echo done",
             "kubectl apply -f x || { echo why; exit 1; }"):
    assert not problems("t", f"set -eu\n{line}\n"), f"wrongly refused: {line}"

r = applied('echo "deployment/a unchanged"; echo "deployment/b configured"')
assert r.returncode == 0 and r.stdout == "deployment/b configured\nwent on\n", r
r = applied('echo "deployment/a unchanged"')
assert r.returncode == 0 and r.stdout.strip() == "went on", r
r = applied('echo "The Deployment is invalid: field is immutable" >&2; exit 1')
assert r.returncode != 0 and "went on" not in r.stdout and "immutable" in r.stderr, r
print(f"{len(PHASES)} phases stop at a refused change")
sys.exit(0)
