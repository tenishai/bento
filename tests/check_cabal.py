"""An older box keeps its cabal settings across an upgrade: liminal's tables must come out of them,
nothing else may change, and a second start must change nothing."""
import subprocess
import sys
import tempfile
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
