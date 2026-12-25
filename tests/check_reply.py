"""What bento-check reads from its helpers. The archivist's whole reply: one that starts with a blank line
is a reply, and only the chat's own prompt and goodbye is not (issue 46). And what the network check's
pod reaches: a pod that couldn't be asked must never look like one that reaches nothing (issue 60)."""
import re
import subprocess
from pathlib import Path

TEXT = (Path(__file__).parents[1] / "phases/99-verify.sh").read_text()
FN = re.search(r"^reply\(\) \{.*\}$", TEXT, re.M)[0]
HEAD = "chat with archivist (streaming, context: chat-1). type :exit to quit.\n────\n"
END = "\n> \nbye.\n"
for out, want in (
        ("> archivist: I keep the notes.\n", "I keep the notes."),
        ("> archivist: \n\nI keep the notes.\nAll of them.\n", "I keep the notes. All of them."),
        ("> archivist: \n", ""),      # an empty reply: a failed model call
        ("> archivist: ", ""),        # an error, which cbl prints to stderr
        ("", "")):                    # cbl stopped before it asked
    got = subprocess.run(["bash", "-c", f"{FN}\nreply"], input=HEAD + out + END, capture_output=True, text=True, check=True).stdout
    assert got == want, (out, got)
FN = re.search(r"^reached\(\) \{\n.*?^\}$", TEXT, re.M | re.S)[0]
for kubectl, want in (("echo 10.43.0.10; echo 10.42.0.5; echo asked", "10.43.0.10 10.42.0.5"),
                      ("echo asked", ""), ("exit 1", "?"), ("echo 10.43.0.10; exit 1", "?")):
    got = subprocess.run(["bash", "-c", f"set -u; P=p DNS='a b'; kubectl() {{ ( {kubectl} ); }}\n{FN}\nreached"],
                         capture_output=True, text=True, check=True).stdout.strip("\n")
    assert got == want, (kubectl, got)
print("replies and the network check are read right")
