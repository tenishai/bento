"""An install step must stop when Kubernetes or helm refuses its change: a hidden failure leaves the old
version running and the install looking fine (issue 59)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
PHASES = sorted(p for p in (ROOT / "phases").glob("*.sh") if not p.name.startswith("99-"))  # 99 is the final check: it reports a failure and goes on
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
# OpenBao's key: made only when it can be written, and put in place only when it is whole.
text = (ROOT / "phases/50-sero.sh").read_text()
block = text[text.index("  KEY=$(readlink"):text.index('umask 022\n', text.index("  KEY=$(readlink")) + len("umask 022\n")]
GOOD = '{"unseal_keys_b64": ["k"], "root_token": "t"}'


def init(reply, writable=True, old_jq=False):
    """The file phase 50 leaves (None: none), whether it asked for a key, and the run."""
    with tempfile.TemporaryDirectory() as d:
        key = Path(d) / "state" / "bao-init.json"
        key.parent.mkdir()
        if not writable:  # a folder in its way, which root can't write to either
            (key.parent / "bao-init.json.new").mkdir()
        (Path(d) / "link").symlink_to(key)
        (Path(d) / "bao").write_text(f"#!/bin/sh\ntouch {d}/asked\n{reply}\n")
        (Path(d) / "bao").chmod(0o755)
        env = {**os.environ, "B": f"{d}/bao"}
        if old_jq:  # jq 1.6 exits 0 on an empty file
            (Path(d) / "bin").mkdir()
            (Path(d) / "bin/jq").write_text(f'#!/bin/sh\nfor f; do :; done\n[ -s "$f" ] || exit 0\nexec {shutil.which("jq")} "$@"\n')
            (Path(d) / "bin/jq").chmod(0o755)
            env["PATH"] = f"{d}/bin:{env['PATH']}"
        r = subprocess.run(["bash", "-c", "set -eu\n" + block.replace("/root/.bao-init.json", f"{d}/link")],
                           capture_output=True, text=True, env=env)
        if key.exists():
            assert not (key.parent / "bao-init.json.new").exists(), "a second copy of the key was left"
        mode = oct(key.stat().st_mode & 0o777) if key.exists() else None
        return key.read_text().strip() if key.exists() else None, mode, (Path(d) / "asked").exists(), r


got, mode, asked, r = init(f"echo '{GOOD}'")
assert (got, mode, asked, r.returncode) == (GOOD, "0o600", True, 0), (got, mode, asked, r)
got, _, asked, r = init(f"echo '{GOOD}'", writable=False)
assert got is None and not asked and r.returncode == 1 and "is the disk full?" in r.stdout, (got, asked, r)
for reply in ("echo '{\"unseal_keys_b64\": [\"k'", "exit 1", "true", "echo '{\"unseal_keys_b64\": [], \"root_token\": \"t\"}'"):
    for old_jq in (False, True):
        got, _, _, r = init(reply, old_jq=old_jq)
        assert got is None and r.returncode == 1 and "what there is of it is in" in r.stdout, (reply, old_jq, got, r)
# The connection dropped after the whole reply came: the key is there, so it is kept.
got, _, _, r = init(f"echo '{GOOD}'; exit 1")
assert got == GOOD and r.returncode == 0, (got, r)
print(f"{len(PHASES)} phases stop at a refused change")
sys.exit(0)
