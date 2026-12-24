"""The links phase 70 gives kobo's sidebar, and which WORK_URL values make one."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[1]
phase = (ROOT / "phases/70-kobo.sh").read_text()
part = phase[phase.index("LINKS= MCP= END="):phase.index('if [ -n "${ROOM_URL:-}" ]')]
CHAT, WORK = "http://127.0.0.1:8081", "https://192.168.1.20:8445/work"


def links(chat="", work=""):
    env = {**os.environ, "CHAT_URL": chat, "WORK_URL": work, "ROOM_URL": ""}
    out = subprocess.run(["bash", "-c", f'. ./env.sh; set -eu\n{part}\necho "$CHAT|$LINKS"'], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[-1]


chat, work = '{label: Chat, url: "http://127.0.0.1:8081/", icon: chat}', f'{{label: Work, url: "{WORK}", icon: work}}'
assert links() == "|"
assert links(CHAT) == f"1|{chat}"
assert links("", WORK) == f"|{work}"   # Work alone does not count as Chat: sign-in's settings for Chat stay out
assert links(CHAT, WORK) == f"1|{chat}, {work}"
for good in ("http://127.0.0.1:8090", "https://work.example/", "https://work.example/a/b", "https://work.example:65535"):
    assert good in links("", good), good
for bad in ("work.example", "ftp://work.example", "https://", "https://work.example:65536", 'https://x/w\n"}, {a: "', "https://x/w\nhttps://x/w", 'https://x/"}, {a: "', "https://x/a b", "https://me:pw@x", "javascript:alert(1)"):
    assert links("", bad) == "|", bad
print("links ok")
