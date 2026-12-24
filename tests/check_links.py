"""The links phase 70 gives kobo's sidebar, and which WORK_URL values make one."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
phase = (ROOT / "phases/70-kobo.sh").read_text()
part = phase[phase.index("LINKS= MCP= END="):phase.index('if [ -n "${ROOM_URL:-}" ]')]
CHAT, WORK = "http://127.0.0.1:8081", "https://192.168.1.20:8445/work"

entry = (ROOT / "box/entrypoint.sh").read_text()
fill = entry[entry.index("yq1() {"):entry.index("\ndone\n", entry.index("yq1() {"))] + "\ndone"
NAMES = "ROOM_URL SLACK_URL CHAT_URL ADMIN_EMAIL ADMIN_PASSWORD MODEL_BASE MODEL_ID BOOT INSTALLER CONFIG CONFIG_DIR PUID PGID"


def carried(work):
    """WORK_URL as the boot Job gets it, after the entrypoint has written the Job."""
    with tempfile.TemporaryDirectory() as out:
        env = {**os.environ, **dict.fromkeys(NAMES.split(), ""), "WORK_URL": work, "M": out}
        subprocess.run(["bash", "-euc", fill.replace("/opt/bento/manifests", str(ROOT / "box/manifests"))], env=env, check=True)
        line = next(x for x in (Path(out) / "bento-bootstrap.yaml").read_text().splitlines() if "name: WORK_URL" in x)
    start, end = "            - {name: WORK_URL, value: '", "'}"
    assert line.startswith(start) and line.endswith(end), line
    value = line[len(start):-len(end)]
    assert "'" not in value.replace("''", ""), line   # nothing ends the quoted string early
    return value.replace("''", "'")


def links(chat="", work="", through=carried):
    work = through(work)
    env = {**os.environ, "CHAT_URL": chat, "WORK_URL": work, "ROOM_URL": ""}
    out = subprocess.run(["bash", "-c", f'. ./env.sh; set -eu\n{part}\necho "$CHAT|$LINKS"'], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[-1]


chat, work = '{label: Chat, url: "http://127.0.0.1:8081/", icon: chat}', f'{{label: Work, url: "{WORK}", icon: work}}'
assert links() == "|"
assert links(CHAT) == f"1|{chat}"
assert links("", WORK) == f"|{work}"   # Work alone does not count as Chat: sign-in's settings for Chat stay out
assert links(CHAT, WORK) == f"1|{chat}, {work}"
for good in ("http://127.0.0.1:8090", "https://work.example/", "https://work.example/a/b", "https://work.example:65535", "https://work.example/work#board"):
    assert good in links("", good), good
for bad in ("work.example", "ftp://work.example", "https://", "https://work.example:65536", 'https://x/w\n"}, {a: "', "https://x/w\nhttps://x/w", 'https://x/"}, {a: "', "https://x/a b", "https://me:pw@x", "javascript:alert(1)", "https://x/w#a#b", "https://x/w#a&b\\", "https://x/'}, {a: '"):
    assert links("", bad) == links("", bad, str) == "|", bad   # also without the entrypoint before it
assert carried("https://x/w#a&b\\ 'c'\n") == "https://x/w#a&b\\ 'c' "
print("links ok")
