# ergon's setup page and its address. /work is ergon's once ergon runs here, and the setup page until
# then: Traefik skips a route whose Service doesn't exist, so nothing restarts when that changes.
# ergon itself is installed from the page, never here.
. /root/kit/env.sh; set -euo pipefail
N=ergon-setup
ROOM=${ROOM_URL:-}; ROOM=${ROOM%/}
# With no sign-in the routes answer this machine's names only, as kobo's MCP server and Chat do, and
# Traefik adds ergon's token to reading the page. Never to its tools or anything that writes: any web
# page open in the person's browser could then send ergon commands.
routes() {
  if [ -n "$ROOM" ]; then python3 $KIT/overlays/ergon/routes.py sign-in $1 | applied -f -
    kubectl -n ergon delete middleware/ergon-reader --ignore-not-found >/dev/null
  else ERGON_TOKEN=$(kubectl -n ergon get secret ergon-serve -o jsonpath='{.data.token}' | base64 -d) \
    python3 $KIT/overlays/ergon/routes.py local $1 | applied -f -; fi
}
if ! setup_on; then
  if kubectl -n $N get deploy ergon-setup >/dev/null 2>&1; then
    # Its rights go first. ergon, if it was installed, keeps running and keeps its address.
    for n in ergon ergon-runners; do kubectl -n $n delete rolebinding/ergon-setup role/ergon-setup --ignore-not-found >/dev/null; done
    kubectl -n $N delete deploy/ergon-setup svc/ergon-setup ingressroute/ergon-setup secret/ergon-setup-env sa/ergon-setup --ignore-not-found >/dev/null
    kubectl delete -f $KIT/overlays/ergon/sero-lane.yaml --ignore-not-found >/dev/null
    echo "ergon's setup page turned off"
  fi
  if ergon_in; then routes ergon
  else kubectl delete -f $KIT/overlays/ergon/model.yaml --ignore-not-found >/dev/null; fi   # only ergon's workers use it
  exit 0
fi
ergon_keys
# Namespace sero is phase 50's, in another lane.
for _ in $(seq 1 60); do kubectl get ns sero >/dev/null 2>&1 && break; sleep 3; done
NOW=$(kubectl -n ergon get deploy ergon-serve -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null || true)
# The installed one's name comes from the cluster and goes into the policy's rule as text, so it may hold
# only what an image's name can. ERGON_IMAGE is the box's own.
case $NOW in *[!A-Za-z0-9._:/@-]*) echo "ergon-serve's image isn't a name this box can allow; only $ERGON_IMAGE may run the reviewers' checks"; NOW= ;; esac
IMAGES="'$ERGON_IMAGE'"; [ -z "$NOW" ] || [ "$NOW" = "$ERGON_IMAGE" ] || IMAGES="$IMAGES, '$NOW'"
sed "s|@IMAGES@|$IMAGES|" $KIT/overlays/ergon/cluster-scoped.yaml | applied -f -
applied -f $KIT/overlays/ergon/sero-lane.yaml
kubectl -n $N create configmap box-model-door --from-file=$KIT/overlays/chat/door.py --dry-run=client -o yaml | kubectl apply -f - >/dev/null
sed "s/@SETTINGS@/$(sha256sum < $KIT/overlays/chat/door.py | cut -c1-16)/" $KIT/overlays/ergon/model.yaml | applied -f -
key() { kubectl -n $N get secret ergon-setup-keys -o jsonpath="{.data.$1}" | base64 -d; }
# BENTO_LISTEN is Docker's <address>:<port>:80 (443 with sign-in), or the same without the address.
PORT=${BENTO_LISTEN:-8080:80}; PORT=${PORT%:*}; PORT=${PORT##*:}; case $PORT in ""|*[!0-9]*) PORT=8080 ;; esac
API=$(kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].addresses[0].ip}:{.subsets[0].ports[0].port}')
trap 'rm -f /tmp/setup.env' EXIT; umask 077
{
  cat <<Y
ERGON_SETUP_SET=ergon
ERGON_SETUP_IMAGE=$ERGON_IMAGE
ERGON_SETUP_API_SERVER=$API
ERGON_SETUP_STATE=/state
ERGON_SETUP_PUBLIC_URL=${ROOM:-http://127.0.0.1:$PORT}/work/setup
ERGON_SETUP_MODEL_BASE=http://box-model.$N.svc.cluster.local:9099/v1
ERGON_SETUP_MODEL_ID=box
ERGON_SETUP_MODEL_KEY_FILE=/keys/model
ERGON_SETUP_SERO_URL=http://sero-lane.kube-system.svc.cluster.local:8089
ERGON_SETUP_SERO_TOKEN_FILE=/sero/token
ERGON_SETUP_SERO_NAMESPACE=ergon
ERGON_SETUP_SERO_PERSON=$HOME_EMAIL
Y
  [ -n "$ROOM" ] || echo "ERGON_SETUP_TOKEN=$(key token)"
  [ -z "$ROOM" ] || cat <<Y
ERGON_SETUP_SESSION_KEY=$(key session)
ERGON_SETUP_OIDC_AUDIENCES=ergon,open-webui,claude-code
ERGON_SETUP_OIDC_ISSUER=$ROOM/dex
ERGON_SETUP_OIDC_INTERNAL_URL=http://dex.kobo.svc.cluster.local:5556/dex
ERGON_SETUP_OIDC_CLIENT_ID=ergon
ERGON_SETUP_OIDC_SECRET_FILE=/oidc/client-secret
Y
} > /tmp/setup.env
kubectl -n $N create secret generic ergon-setup-env --from-env-file=/tmp/setup.env --dry-run=client -o yaml | kubectl apply -f - >/dev/null
SUM=$(sha256sum < /tmp/setup.env | cut -c1-16); rm -f /tmp/setup.env
sed "s/@SETTINGS@/$SUM/" $KIT/overlays/ergon/helper.yaml | applied -f -
routes setup
kubectl -n $N rollout status deploy/box-model --timeout=180s
kubectl -n $N rollout status deploy/ergon-setup --timeout=180s
echo "ergon's setup page: ${ROOM:-http://127.0.0.1:$PORT}/work/setup"
