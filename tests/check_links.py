"""The addresses a person gives the box: through the entrypoint, then each phase's check of its own."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
SH = os.environ.get("BOX_SH", "sh")   # the box's is BusyBox
phase = (ROOT / "phases/70-kobo.sh").read_text()
part = phase[phase.index("LINKS= MCP= END="):phase.index('if [ -n "${ROOM_URL:-}" ]')]
CHAT, WORK = "http://127.0.0.1:8081", "https://192.168.1.20:8445/work"

entry = (ROOT / "box/entrypoint.sh").read_text()
fill = entry[entry.index("yq1() {"):entry.index("\ndone\n", entry.index("yq1() {"))] + "\ndone"
TYPED = "ROOM_URL SLACK_URL CHAT_URL WORK_URL ERGON_SETUP BENTO_LISTEN ADMIN_EMAIL MODEL_BASE MODEL_ID PUID PGID ADMIN_PASSWORD".split()
NAMES = [*TYPED, "BOOT", "INSTALLER", "CONFIG", "CONFIG_DIR"]


def carried(value, name="WORK_URL"):
    """A setting as the boot Job gets it, after the entrypoint has written the Job."""
    with tempfile.TemporaryDirectory() as out:
        env = {**os.environ, **dict.fromkeys(NAMES, ""), name: value, "M": out}
        subprocess.run([SH, "-euc", fill.replace("/opt/bento/manifests", str(ROOT / "box/manifests"))], env=env, check=True)
        line = next(x for x in (Path(out) / "bento-bootstrap.yaml").read_text().splitlines() if f"name: {name}," in x)
    start, end = f"            - {{name: {name}, value: '", "'}"
    assert line.startswith(start) and line.endswith(end), line
    value = line[len(start):-len(end)]
    assert "'" not in value.replace("''", ""), line   # nothing ends the quoted string early
    return value.replace("''", "'")


def links(chat="", work="", through=carried, setup="off"):
    work = through(work)
    env = {**os.environ, "CHAT_URL": chat, "WORK_URL": work, "ROOM_URL": "", "ERGON_SETUP": setup}
    out = subprocess.run(["bash", "-c", f'. ./env.sh; set -eu\n{part}\necho "$CHAT|$LINKS"'], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[-1]


chat, work = '{label: Chat, url: "http://127.0.0.1:8081/", icon: chat}', f'{{label: Work, url: "{WORK}", icon: work}}'
assert links() == "|"
assert links(CHAT) == f"1|{chat}"
assert links("", WORK) == f"|{work}"   # Work alone does not count as Chat: sign-in's settings for Chat stay out
assert links(CHAT, WORK) == f"1|{chat}, {work}"
own = '{label: Work, url: "/work", icon: work}'   # the room's own Work page, on with Chat
assert links(CHAT, setup="") == f"1|{chat}, {own}"
assert links(CHAT, WORK, setup="") == f"1|{chat}, {work}"   # an address a person gave wins
assert links(setup="") == "|"
for good in ("http://127.0.0.1:8090", "https://work.example/", "https://work.example/a/b", "https://work.example:65535", "https://work.example/work#board"):
    assert good in links("", good), good
for bad in ("work.example", "ftp://work.example", "https://", "https://work.example:65536", 'https://x/w\n"}, {a: "', "https://x/w\nhttps://x/w", 'https://x/"}, {a: "', "https://x/a b", "https://me:pw@x", "javascript:alert(1)", "https://x/w#a#b", "https://x/w#a&b\\", "https://x/'}, {a: '"):
    assert links("", bad) == links("", bad, str) == "|", bad   # also without the entrypoint before it

# Nothing a person types stops the box at the entrypoint, or changes on the way to its phase.
for name in TYPED:
    assert carried("https://x/w#a&b\\ 'c' \"d\"", name) == "https://x/w#a&b\\ 'c' \"d\"", name
    assert name == "ADMIN_PASSWORD" or carried("a\nb\n", name) == "a b ", name


def says(script, **env):
    out = subprocess.run(["bash", "-euc", script], cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True)
    return out.returncode, out.stdout


# ROOM_URL: a bad one stops the phase, because without it the room has no sign-in.
signin = (ROOT / "phases/65-signin.sh").read_text()
signin = signin[signin.index("ROOM_URL=${ROOM_URL%/}\ncase"):signin.index("\nH=")] + '\necho "ok $ROOM_URL"'
for good in ("https://192.168.1.20:8443", "https://room.example", "https://room.example:8443/"):
    assert says(signin, ROOM_URL=carried(good, "ROOM_URL"), ADMIN_PASSWORD="p") == (0, f"ok {good.rstrip('/')}\n"), good
for bad in ("http://room.example", "https://", "https://room.example/#home", "https://room.example/kobo", "https://room.example:8443#", "room.example"):
    code, out = says(signin, ROOM_URL=carried(bad, "ROOM_URL"))
    assert code == 1 and "must be https://" in out, (bad, code, out)
# A box with sign-in doesn't start without a password of its own, and says so before it changes anything.
start = entry[:entry.index("# k3s will not start without")]
assert says(signin, ROOM_URL="https://room.example", ADMIN_PASSWORD="")[0] == 1   # the phase as well
assert "mkdir" not in start and "ip route" not in start


def starts(room, password=""):
    env = {**os.environ, "ROOM_URL": room, "ADMIN_PASSWORD": password, "MODEL_ID": ""}
    out = subprocess.run([SH, "-c", start + "\necho started"], env=env, capture_output=True, text=True)
    assert (out.returncode, out.stdout) in ((0, "started\n"), (1, "")), out
    assert out.returncode == 0 or "ADMIN_PASSWORD" in out.stderr, out
    return out.returncode == 0


assert starts("") and starts("", "k0b0")   # no sign-in, so no password
for room in ("https://192.168.1.20:8443", "https://room.example", "https://localhost:8443", "x"):
    assert not starts(room) and not starts(room, "k0b0") and starts(room, "it's # mine"), room
# SLACK_URL: a bad one is as if it were not given.
slack = phase[phase.index("case ${SLACK_URL:-} in *["):phase.index("case ${SLACK_URL:-} in\n")] + 'echo "<$SLACK_URL>"'
for good in ("https://m.tailnet.ts.net", "https://m.tailnet.ts.net/box/"):
    assert says(slack, SLACK_URL=carried(good, "SLACK_URL")) == (0, f"<{good}>\n"), good
for bad in ("https://m.tailnet.ts.net/#x", 'https://m"}', "https://m\n"):
    code, out = says(slack, SLACK_URL=carried(bad, "SLACK_URL"))
    assert code == 0 and "as if it were not given" in out and out.endswith("<>\n"), (bad, code, out)
# kobo restarts when its settings change, and only then: its pod carries their hash (issue 72).
settings = phase[phase.index('[ -z "$LINKS" ] || echo "sidebar_links'):phase.index("applied -f /root/kobo/k8s/cluster/rbac.yaml")]
assert "applied -k $O" in phase[phase.index(settings) + len(settings):]   # written before kobo is applied


def pod_hash(mcp="", org="a"):
    with tempfile.TemporaryDirectory() as o:
        for name, text in {"config.yaml": "room: home\n", "org.yaml": org, "gh": "x", "kustomization.yaml": "patches:\n"}.items():
            (Path(o) / name).write_text(text)
        code, _ = says(f"set -u\n{settings}", O=o, LINKS="", MCP=mcp)
        assert code == 0
        line = next(x for x in (Path(o) / "kustomization.yaml").read_text().splitlines() if "annotations/bento~1config" in x)
        value = line.rsplit('value: "', 1)[1].removesuffix('"}')
        assert len(value) == 16, line
        return value


assert pod_hash() == pod_hash() != pod_hash(mcp='redirect_hosts: ["192.168.1.20:8444"]')
assert pod_hash() != pod_hash(org="b")
# CHAT_URL: chat_on says why.
assert "Chat is off" in says(". ./env.sh; chat_on || :", CHAT_URL=carried("http://127.0.0.1:8081/#x", "CHAT_URL"), ROOM_URL="")[1]
print("links ok")
