"""bento-check's archivist check reads the whole reply: one that starts with a blank line is a reply, and
only the chat's own prompt and goodbye is not (issue 46)."""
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
print("replies are read whole")
