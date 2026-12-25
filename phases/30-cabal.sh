. /root/kit/env.sh; set -eu
clone cabal $CABAL_TAG
cd /root/cabal
# the Fernet key without Python's cryptography.
FK=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')
if [ ! -s k8s/secret.yaml ]; then
  sed -e "0,/REPLACE_ME/s//$FK/" -e "0,/REPLACE_ME/s//sk-$(rand)/" -e "0,/REPLACE_ME/s//unused/" k8s/secret.example.yaml > k8s/secret.yaml
  grep -q REPLACE_ME k8s/secret.yaml && { echo "secret.yaml still has placeholders"; exit 1; }
  python3 $KIT/overlays/cabal/patch-config.py k8s
fi
unset FK
# The model (env.sh) on every boot: personas call it directly, with no LiteLLM proxy.
RESTART=
# With no model in the settings, cabal's own personas keep what they shipped with and cannot
# think until one is set; agents are not affected (they call the room's model gateway).
if [ -n "$MODEL_ID" ]; then python3 $KIT/overlays/cabal/set-model.py k8s | tee /tmp/set-model.out; else
  : > /tmp/set-model.out
  # set-model.py is also what takes cabal's own LiteLLM proxy out of what gets applied. Without
  # this line a box with no model started that proxy on every boot, deleted it a few lines down,
  # and the build baked its 409 MB image in.
  sed -i '/^  - litellm\.yaml$/d' k8s/kustomization.yaml
fi
grep -q 'set-model: changed' /tmp/set-model.out && RESTART=1
if grep -q '^    \[liminal\]' k8s/configmap.yaml; then python3 $KIT/overlays/cabal/drop-liminal.py k8s; RESTART=1; fi
# A box from bento 0.1.0 or before gave its login a day; cabal's settings are kept across upgrades.
if grep -q '^    operator_token_ttl_seconds = 86400$' k8s/configmap.yaml; then
  sed -i 's/^    operator_token_ttl_seconds = 86400$/    operator_token_ttl_seconds = 2592000/' k8s/configmap.yaml; RESTART=1
fi
kubectl apply -k k8s/ 2>&1 | grep -v unchanged || true
# The key reaches cabal-core as MODEL_API_KEY ("none" for a server that takes no key).
OLD=$(kubectl -n cabal get secret model-key -o jsonpath='{.data.key}' 2>/dev/null || true)
printf '%s' "${MODEL_API_KEY:-none}" > /tmp/model-key
kubectl -n cabal create secret generic model-key --from-file=key=/tmp/model-key --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f /tmp/model-key
[ "$OLD" = "$(kubectl -n cabal get secret model-key -o jsonpath='{.data.key}')" ] || RESTART=1
# An install from before the proxy was dropped still has it running.
kubectl -n cabal delete deploy/cabal-litellm svc/cabal-litellm --ignore-not-found 2>&1 | grep -v "not found" || true
# cabal reads identity.toml and its env at start; a changed model needs one restart.
[ -n "$RESTART" ] && kubectl -n cabal rollout restart deploy/cabal-core >/dev/null
kubectl -n cabal rollout status deploy/cabal-core --timeout=300s
# cbl comes from PyPI (tenish-cabal); the box image already has it.
command -v cbl >/dev/null || uv tool install -q --python 3.12 "tenish-cabal==${CABAL_TAG#v}"
pf cabal cabal-core 7400:7400
export CABAL_URL=http://127.0.0.1:7400
cabal_login
# An install from before liminal was dropped still runs it. Its token reads the secrets cabal keeps
# and lasts a year, so cabal is told to refuse it first; if that fails, the next start tries again.
if kubectl get ns liminal >/dev/null 2>&1; then
  if printf 'Authorization: Bearer %s' "$(cat /root/.cabal/token)" | curl -fsS -o /dev/null -H @- -H 'Content-Type: application/json' \
    -d '{"sub": "service:liminal"}' $CABAL_URL/admin/token/revoke; then
    kubectl delete ns liminal --wait=false >/dev/null; echo "liminal removed, and its cabal token revoked"
  else echo "liminal's cabal token could not be revoked; liminal stays until the next start"; fi
fi
