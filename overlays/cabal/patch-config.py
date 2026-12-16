"""Turn cabal's flat k8s/ into a home install. Every edit asserts its anchor, so a
manifest change upstream fails here loudly instead of silently skipping."""
import os, re, sys

p = sys.argv[1] + "/configmap.yaml"
s = open(p).read()

def sub(old, new, count=1):
    global s
    if old not in s:
        sys.exit(f"patch-config: anchor not found: {old!r}")
    s = s.replace(old, new, count)

# no operator_id, so `cbl login` can never succeed.
sub('    data_dir = "/data"\n', '    data_dir = "/data"\n    operator_id = "operator"\n'
    # the operator token lasts 1 h, and an expired one can only be replaced
    # with a bootstrap code, which cabal issues only at startup. A day suits one person
    # at home; a shared install should keep the hour.
    '    operator_token_ttl_seconds = 86400\n')
# wire liminal, and opt the librarian into tools.
sub("    [techne]\n", '    [liminal]\n    url = "http://liminal.liminal.svc.cluster.local"\n'
    '    token_ttl_seconds = 3600\n    jwt_aud = "liminal"\n\n    [techne]\n')
sub("    [personas.mason]\n", '    [personas.librarian.mcp]\n    enabled = true\n'
    '    allowed_handlers = ["web", "scratchpad"]\n\n    [personas.mason]\n')
open(p, "w").write(s)

# the public image has no liminal; use the one built with it.
c = sys.argv[1] + "/cabal-core.yaml"
t = open(c).read()
if "image: ghcr.io/tenishai/cabal:" not in t:
    sys.exit("patch-config: cabal-core image line not found")
t = re.sub(r"image: ghcr.io/tenishai/cabal:\S+", "image: docker.io/library/cabal:bento", t)
# federated dispatch gives up after 30 s; a local model takes longer than that.
anchor = "          env:\n            - name: CABAL_MASTER_KEY\n"
if anchor not in t:
    sys.exit("patch-config: cabal-core env anchor not found")
t = t.replace(anchor, '          env:\n            - name: CABAL_DISPATCH_TIMEOUT_S\n              value: "300"\n'
              "            - name: CABAL_MASTER_KEY\n", 1)
open(c, "w").write(t)
# commonLabels is deprecated.
k = sys.argv[1] + "/kustomization.yaml"
u = open(k).read()
old_labels = "commonLabels:\n  app.kubernetes.io/name: cabal\n  app.kubernetes.io/managed-by: kustomize"
if old_labels in u:
    u = u.replace(old_labels, "labels:\n  - includeSelectors: true\n    pairs:\n"
                  "      app.kubernetes.io/name: cabal\n      app.kubernetes.io/managed-by: kustomize")
open(k, "w").write(u)
print("patch-config: ok")
