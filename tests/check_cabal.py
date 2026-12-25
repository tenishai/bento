"""An older box keeps its cabal settings across an upgrade: liminal's tables must come out of them,
nothing else may change, and a second start must change nothing. And the box's login to cabal: when it is
left alone, renewed, or replaced."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DROP = Path(__file__).parents[1] / "overlays/cabal/drop-liminal.py"
FRESH = """data:
  identity.toml: |
    [auth]
    operator_token_ttl_seconds = 86400

    [techne]
    enabled = true

    [personas.librarian]
    enabled = true

    [personas.mason]
    enabled = false
"""
# What an earlier bento's patch-config.py put in, word for word.
OLD = FRESH.replace("    [techne]\n", '    [liminal]\n    url = "http://liminal.liminal.svc.cluster.local"\n'
                    '    token_ttl_seconds = 3600\n    jwt_aud = "liminal"\n\n    [techne]\n')
OLD = OLD.replace("    [personas.mason]\n", '    [personas.librarian.mcp]\n    enabled = true\n'
                  '    allowed_handlers = ["web", "scratchpad"]\n\n    [personas.mason]\n')
LAST = FRESH + '\n    [liminal]\n    url = "x"\n'   # the table at the end of the block


def dropped(text):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "configmap.yaml"
        p.write_text(text)
        subprocess.run([sys.executable, str(DROP), d], check=True)
        return p.read_text()


assert OLD.count("liminal") > 1 and "librarian.mcp" in OLD
assert dropped(OLD) == FRESH
assert dropped(FRESH) == FRESH
assert dropped(LAST).rstrip() == FRESH.rstrip()
print("cabal settings ok")

ROOT = Path(__file__).parents[1]
phase = (ROOT / "phases/30-cabal.sh").read_text()
longer = phase[phase.index("if grep -q '^    operator_token_ttl_seconds"):phase.index("kubectl apply -k k8s/")]
for had in ("86400", "2592000", "3600"):   # only the day an earlier bento wrote is changed, and only once
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "k8s").mkdir()
        f = Path(d) / "k8s/configmap.yaml"
        f.write_text(FRESH.replace("86400", had))
        out = subprocess.run(["bash", "-euc", "RESTART=\n" + longer + 'echo "<$RESTART>"'], cwd=d, check=True, capture_output=True, text=True).stdout
        want = "2592000" if had == "86400" else had
        assert f.read_text() == FRESH.replace("86400", want) and out == ("<1>\n" if had == "86400" else "<>\n"), had
assert "operator_token_ttl_seconds = 2592000" in (ROOT / "overlays/cabal/patch-config.py").read_text()

DAY = 86400
FAKES = {
    # cabal's answer to the login: the file "answer", or 200 for one that logged in or was renewed.
    "curl": 'cat > /dev/null; [ -e fresh ] && printf 200 || cat answer',
    # Codes work once cabal is up with a new one: "code" holds the one cabal takes.
    "cbl": 'echo "cbl $*" >> did; case "$1 $2" in "token renew") [ ! -e no-renew ] && touch fresh;; '
           '"login --code") [ "$3" = "$(cat code)" ] && echo new > cabal/token;; esac',
    "kubectl": 'echo "kubectl $*" >> did; case "$*" in *logs*) echo "x cabal.bootstrap_code code=$(cat log) x";; '
               '*"rollout restart deploy/cabal-core"*) cat after > code; cat after > log;; '
               '*"get secret kobo-cabal"*jsonpath*) base64 < kobo-has;; *"get secret kobo-cabal"*) [ -e kobo-has ];; esac',
    "sleep": ":",
}
if not shutil.which("flock"):
    FAKES["flock"] = ":"   # macOS


def token(days):
    body = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + days * DAY}).encode()).decode().rstrip("=")
    return f"h.{body}.s"


def login(days=None, answer="200", log="used", code="none", after="new", renew=True, kobo=None, script="cabal_login"):
    """What a run did, and how it ended. `days` left on the saved login; None: no login."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for n in ("bin", "cabal"):
            (d / n).mkdir()
        for n, body in FAKES.items():
            (d / "bin" / n).write_text("#!/bin/bash\n" + body + "\n")
            (d / "bin" / n).chmod(0o755)
        for n, text in dict(answer=answer, log=log, code=code, after=after, did="").items():
            (d / n).write_text(text)
        if days is not None:
            (d / "cabal/token").write_text(token(days))
        if kobo is not None:
            (d / "kobo-has").write_text((d / "cabal/token").read_text() if kobo == "same" else kobo)
        if not renew:
            (d / "no-renew").touch()
        env = (ROOT / "env.sh").read_text().replace("/root/.cabal", str(d / "cabal"))
        env = env.replace("export PATH=", f"export PATH={d}/bin:")
        (d / "env.sh").write_text(env)
        text = script if script == "cabal_login" else (ROOT / script).read_text()
        text = text.replace("/root/kit/env.sh", str(d / "env.sh")).replace("ln -sfn /state/cabal /root/.cabal\n", "").replace("/root/.cabal", str(d / "cabal"))
        out = subprocess.run(["bash", "-euc", f". {d}/env.sh; CABAL_URL=http://cabal:7400\n{text}"], cwd=d, capture_output=True, text=True)
        did = (d / "did").read_text()
        return out.returncode, out.stdout, did


RESTART = "rollout restart deploy/cabal-core"
code, out, did = login(24)
assert (code, out, did) == (0, "", ""), (out, did)                      # more than 23 days left: nothing to do
code, out, did = login(22)
assert code == 0 and "renewed" in out and RESTART not in did, (out, did)
assert login(22, renew=False)[0] == 1                                   # a renewal that failed says so
code, out, did = login(0.5)
assert code == 0 and "renewed" in out, out                              # a login from an older bento
code, out, did = login(None, log="c1", code="c1")
assert code == 0 and "ok" in out and RESTART not in did, (out, did)     # a new box: cabal's code is good
code, out, did = login(-1, answer="401", log="c1", code="c1")
assert code == 0 and "ok" in out and RESTART not in did, (out, did)     # ended, and cabal has just started
code, out, did = login(-1, answer="401")
assert code == 0 and "ok" in out and did.count(RESTART) == 1, (out, did)   # ended, code used: cabal is restarted
code, out, did = login(25, answer="401")
assert code == 0 and did.count(RESTART) == 1, (out, did)                # refused with time left (cabal's keys changed)
code, out, did = login(-1, answer="401", after="")
assert code == 1 and "FAILED" in out, out
for answer in ("000", "500"):                                           # cabal is down: don't touch it
    code, out, did = login(-1, answer=answer)
    assert code == 1 and "doesn't answer" in out and RESTART not in did, (answer, out, did)

# The hourly job.
JOB = "box/renew-login.sh"
GIVE, KOBO = "create secret generic kobo-cabal", "rollout restart deploy/kobo"
assert login(None, script=JOB)[:2] == (0, "not installed yet\n")
assert login(24, script=JOB)[:2] == (0, "not installed yet\n")          # phase 70 hasn't given kobo one yet
code, out, did = login(24, kobo="same", script=JOB)
assert code == 0 and GIVE not in did and KOBO not in did, (out, did)    # nothing changed: kobo is left alone
code, out, did = login(24, kobo="old", script=JOB)
assert code == 0 and GIVE in did and KOBO in did, (out, did)            # a handover cut short is finished next time
code, out, did = login(-1, answer="401", kobo="same", script=JOB)
assert code == 0 and RESTART in did and GIVE in did and KOBO in did, (out, did)
code, out, did = login(-1, answer="000", kobo="same", script=JOB)
assert code == 1 and GIVE not in did, (out, did)
print("cabal login ok")
