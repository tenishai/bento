. /root/kit/env.sh; set -eu
clone sero $SERO_TAG
cd /root/sero
helm_repo openbao https://openbao.github.io/openbao-helm
# OpenBao goes in namespace sero, where sero's NetworkPolicy expects it.
kubectl create ns sero --dry-run=client -o yaml | kubectl apply -f - >/dev/null
api_moved || { echo "could not put the API server's new address in the network rules"; exit 1; }
helm upgrade --install sero-openbao $OPENBAO_REF --version $OPENBAO_CHART --namespace sero \
  -f deploy/openbao/values/values-base.yaml -f deploy/openbao/values/values-dev.yaml -f $KIT/overlays/sero-oidc/openbao-values-home.yaml >/dev/null; echo "openbao: installed"
# The StatefulSet is OnDelete: an upgraded spec reaches the pod only when the pod is recreated.
if kubectl -n sero get pod sero-openbao-0 >/dev/null 2>&1 && ! kubectl -n sero get pod sero-openbao-0 -o jsonpath='{.spec.containers[0].env[*].name}' | grep -q SSL_CERT_FILE; then
  kubectl -n sero delete pod sero-openbao-0 --wait=true >/dev/null; echo "openbao: pod recreated for the new spec"
fi
for i in $(seq 1 60); do [ "$(kubectl -n sero get pod sero-openbao-0 -o jsonpath='{.status.phase}' 2>/dev/null)" = Running ] && break; sleep 3; done
B="kubectl -n sero exec sero-openbao-0 -- bao"
# `bao status` exits 2 while it is sealed, and still answers.
for i in $(seq 1 60); do $B status -format=json >/tmp/st 2>/dev/null || true; [ -s /tmp/st ] && break; sleep 3; done
[ -s /tmp/st ] || { echo "OpenBao didn't answer within 3 minutes"; exit 1; }
if jq -e '.initialized==false' /tmp/st >/dev/null; then
  # The key is in this one reply and nowhere else. The disk is tried first, before there is a key to
  # lose; the reply is read back, and only then takes the file's name.
  KEY=$(readlink -f /root/.bao-init.json); umask 077
  head -c 16384 /dev/zero > "$KEY.new" || { echo "can't write $KEY.new, so OpenBao was not set up: is the disk full?"; exit 1; }
  $B operator init -key-shares=1 -key-threshold=1 -format=json > "$KEY.new" || true  # what came back decides, below
  # -s: jq 1.6 calls an empty file fine.
  [ -s "$KEY.new" ] && jq -e '(.unseal_keys_b64[0] | length > 0) and (.root_token | length > 0)' "$KEY.new" >/dev/null \
    || { echo "OpenBao's key was not saved; what there is of it is in $KEY.new"; exit 1; }
  sync "$KEY.new"; mv "$KEY.new" "$KEY"; umask 022
fi
$B status -format=json >/tmp/st 2>/dev/null || true
if jq -e '.sealed==true' /tmp/st >/dev/null; then
  K=$(jq -r '.unseal_keys_b64[0]' /root/.bao-init.json); $B operator unseal "$K" >/dev/null; unset K
fi
T=$(jq -r .root_token /root/.bao-init.json)
kubectl -n sero exec sero-openbao-0 -- env BAO_TOKEN="$T" bao secrets list -format=json | jq -e 'has("kv/")' >/dev/null \
  || kubectl -n sero exec sero-openbao-0 -- env BAO_TOKEN="$T" bao secrets enable -path=kv kv-v2
$B status -format=json | jq -c '{initialized, sealed, version}'
applied -k k8s/base
applied -f k8s/cluster/
sed "s/HOME_EMAIL/$HOME_EMAIL/g" $KIT/overlays/sero/config.yaml > /tmp/sero-config.yaml
kubectl -n sero create configmap sero-config --from-file=config.yaml=/tmp/sero-config.yaml --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl -n sero create secret generic sero-bootstrap --from-literal=SERO_DATABASE_URL=sqlite:////data/sero.db \
  --from-literal=BAO_TOKEN="$T" --dry-run=client -o yaml | kubectl apply -f - >/dev/null; unset T
# the standalone image is a placeholder.
# The tag is pinned, so pull only when missing (the box runs offline; sero ships Always).
sed -e "s#<registry-host>/<path>/sero:<tag>#ghcr.io/tenishai/sero:$SERO_TAG#" -e "s#imagePullPolicy: Always#imagePullPolicy: IfNotPresent#" deploy/sero/standalone/deployment.yaml | applied -n sero -f -
applied -n sero -f deploy/sero/standalone/service.yaml
# sero reads the cluster's signing keys over the cluster's own https (service_callers), so it trusts
# the cluster CA. Set once the Deployment exists: on a first install there is nothing to set it on before.
kubectl -n sero set env deploy/sero SSL_CERT_FILE=/var/run/secrets/kubernetes.io/serviceaccount/ca.crt >/dev/null
# sero reads its config at start, so a changed one restarts it.
kubectl -n sero patch deploy sero --type=merge -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"bento/config\":\"$(sha256sum < /tmp/sero-config.yaml | cut -c1-16)\"}}}}}" >/dev/null || exit 1
kubectl -n sero rollout status deploy/sero --timeout=300s
pf sero sero 8000:8000
H="x-forwarded-email: $HOME_EMAIL"
curl -s --retry 5 --retry-connrefused -H "$H" -H 'Content-Type: application/json' http://127.0.0.1:8000/api/admin/allow-list -d "{\"email\":\"$HOME_EMAIL\",\"notes\":\"home\"}" >/dev/null
