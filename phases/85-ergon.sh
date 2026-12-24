# ergon's setup page and its address. /work is ergon's once ergon runs here, and the setup page until
# then: Traefik skips a route whose Service doesn't exist, so nothing restarts when that changes.
# ergon itself is installed from the page, never here.
. /root/kit/env.sh; set -eu
N=ergon-setup
if ! setup_on; then
  if kubectl -n $N get deploy ergon-setup >/dev/null 2>&1; then
    # Its rights go first. ergon, if it was installed, keeps running and keeps its address.
    for n in ergon ergon-runners; do kubectl -n $n delete rolebinding/ergon-setup role/ergon-setup --ignore-not-found >/dev/null; done
    kubectl -n $N delete deploy/ergon-setup svc/ergon-setup ingressroute/ergon-setup secret/ergon-setup-env --ignore-not-found >/dev/null
    echo "ergon's setup page turned off"
  fi
  exit 0
fi
ergon_keys
sed "s|@IMAGE@|$ERGON_IMAGE|" $KIT/overlays/ergon/cluster-scoped.yaml | kubectl apply -f - | grep -v unchanged || true
ROOM=${ROOM_URL:-}; ROOM=${ROOM%/}
API=$(kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].addresses[0].ip}:{.subsets[0].ports[0].port}')
{
  cat <<Y
ERGON_SETUP_SET=ergon
ERGON_SETUP_IMAGE=$ERGON_IMAGE
ERGON_SETUP_API_SERVER=$API
ERGON_SETUP_STATE=/state
Y
  [ -z "$ROOM" ] || cat <<Y
ERGON_SETUP_PUBLIC_URL=$ROOM/work/setup
ERGON_SETUP_OIDC_ISSUER=$ROOM/dex
ERGON_SETUP_OIDC_INTERNAL_URL=http://dex.kobo.svc.cluster.local:5556/dex
ERGON_SETUP_OIDC_CLIENT_ID=ergon
ERGON_SETUP_OIDC_SECRET_FILE=/oidc/client-secret
Y
} > /tmp/setup.env
kubectl -n $N create secret generic ergon-setup-env --from-env-file=/tmp/setup.env --dry-run=client -o yaml | kubectl apply -f - >/dev/null
SUM=$(sha256sum < /tmp/setup.env | cut -c1-16); rm -f /tmp/setup.env
sed "s/@SETTINGS@/$SUM/" $KIT/overlays/ergon/helper.yaml | kubectl apply -f - | grep -v unchanged || true
# The routes. With no sign-in they answer this machine's names only, as kobo's MCP server and Chat do,
# and Traefik adds ergon's token to reading the page. Never to its tools or anything that writes: any
# web page open in the person's browser could then send ergon commands.
python3 $KIT/overlays/ergon/routes.py "$([ -n "$ROOM" ] && echo sign-in || echo local)" \
  "$(kubectl -n ergon get secret ergon-serve -o jsonpath='{.data.token}' | base64 -d)" | kubectl apply -f - | grep -v unchanged || true
[ -z "$ROOM" ] || kubectl -n ergon delete middleware/ergon-reader --ignore-not-found >/dev/null
kubectl -n $N rollout status deploy/ergon-setup --timeout=180s
echo "ergon's setup page: ${ROOM:-this room}/work/setup"
