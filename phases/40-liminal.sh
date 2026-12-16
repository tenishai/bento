. /root/kit/env.sh; set -eu
clone liminal $LIMINAL_TAG
mkdir -p /root/liminal/k8s/overlays && rm -rf /root/liminal/k8s/overlays/home && cp -r $KIT/overlays/liminal /root/liminal/k8s/overlays/home
export CABAL_URL=http://127.0.0.1:7400; pf cabal cabal-core 7400:7400
kubectl create ns liminal --dry-run=client -o yaml | kubectl apply -f - >/dev/null
# liminal's cabal service token lasts a year, cabal's longest. Each boot replaces one that has
# less than 300 days left. liminal reads it from its environment, so it restarts with the new one.
days_left() { python3 -c 'import base64, json, sys, time
p = sys.stdin.read().split(".")[1]
print(int((json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))["exp"] - time.time()) // 86400))'; }
OLD=$(kubectl -n liminal get secret liminal-secrets -o jsonpath='{.data.LIMINAL_CABAL_TOKEN}' 2>/dev/null | base64 -d || true)
LEFT=$([ -z "$OLD" ] || printf %s "$OLD" | days_left); RENEWED=
if [ -z "$OLD" ] || [ "$LEFT" -lt 300 ]; then
  TOK=$(cbl token mint-service --sub service:liminal --scope secrets-fetch --aud cabal-core --ttl-days 365 | tail -1)
  [ "$(printf %s "$TOK" | tr -cd . | wc -c)" = 2 ] || { echo "token mint failed"; exit 1; }
  kubectl -n liminal create secret generic liminal-secrets --from-literal=LIMINAL_CABAL_TOKEN="$TOK" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null; unset TOK
  [ -z "$OLD" ] || { RENEWED=1; echo "liminal's cabal token had $LEFT days left; renewed"; }
fi
unset OLD
kubectl apply -k /root/liminal/k8s/overlays/home | grep -v unchanged || true
[ -z "$RENEWED" ] || kubectl -n liminal rollout restart deploy/liminal >/dev/null
kubectl -n liminal rollout status deploy/liminal --timeout=240s
# cabal needs liminal up before its MCP wiring settles.
kubectl -n cabal rollout restart deploy/cabal-core >/dev/null; kubectl -n cabal rollout status deploy/cabal-core --timeout=240s
