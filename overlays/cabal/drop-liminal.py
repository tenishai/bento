"""Take liminal out of the cabal settings an earlier bento wrote. They are kept across upgrades,
and a cabal built without liminal refuses to start while they name it."""
import re, sys

p = sys.argv[1] + "/configmap.yaml"
s = open(p).read()
for table in ("liminal", "personas.librarian.mcp"):
    # A table runs to the next one, or to the end of the block.
    s = re.sub(rf"^    \[{re.escape(table)}\]\n(?:(?!    \[)(?:    .*)?\n)*", "", s, flags=re.M)
open(p, "w").write(s)
