# The k3s issuer route: sero's JWT lane against the cluster's own service-account issuer.
. /root/kit/env.sh; set -eu
API=$(kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].addresses[0].ip}:{.subsets[0].ports[0].port}')
echo "control plane endpoint: $API"
kubectl apply -f $KIT/overlays/sero-oidc/issuer-discovery.yaml | grep -v unchanged || true
# sero's NetworkPolicy: replace the RFC 5737 API-server placeholder with the real endpoint.
kubectl kustomize /root/sero/k8s/base | python3 -c "
import sys, yaml
ip, port = '$API'.split(':')
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
out = []
for d in docs:
    if d.get('kind') != 'NetworkPolicy': continue
    n = 0
    for rule in d['spec'].get('egress', []):
        for to in rule.get('to', []):
            if to.get('ipBlock', {}).get('cidr') == '198.51.100.0/24':
                to['ipBlock']['cidr'] = ip + '/32'; rule['ports'] = [{'protocol': 'TCP', 'port': int(port)}]; n += 1
    if n: out.append(d); print(d['metadata']['name'], 'api rule ->', ip, port, file=sys.stderr)
print(yaml.safe_dump_all(out))
" > /tmp/sero-np.yaml
kubectl apply -f /tmp/sero-np.yaml

# On a k3s other than bento's own, needs once, as root on its node (k3s turns anonymous auth off, so the
# issuer's discovery is unreadable to OpenBao):
#   printf 'kube-apiserver-arg:\n  - anonymous-auth=true\n' > /etc/rancher/k3s/config.yaml && systemctl restart k3s
code=$(curl -sk -o /dev/null -w '%{http_code}' https://$API/.well-known/openid-configuration)
[ "$code" = 200 ] || { echo "issuer discovery is not anonymously readable ($code): apply the k3s config above first"; exit 1; }

ISS=$(kubectl get --raw /.well-known/openid-configuration | jq -r .issuer)
pf sero sero 8000:8000
H="x-forwarded-email: $HOME_EMAIL"; U=http://127.0.0.1:8000/api
phase() {
  j=$(curl -s -H "$H" -H 'Content-Type: application/json' $U/admin/apply/$1 -d "$2" | jq -r '.job_id // empty')
  [ -n "$j" ] || { echo "$1: not started"; exit 1; }
  for i in $(seq 1 60); do s=$(curl -s -H "$H" $U/admin/jobs/$j); case $(echo "$s" | jq -r .state) in queued|running) sleep 3;; *) break;; esac; done
  echo "$1: $(echo "$s" | jq -r '.state + " " + (.error // "")')"
  [ "$(echo "$s" | jq -r .state)" = done ] || exit 1
}
phase root-config "{\"apply\":true,\"jwt_discovery_url\":\"$ISS\"}"
phase team-onboarding "{\"apply\":true,\"team\":\"home\",\"cluster\":\"bento\",\"oidc_discovery_url\":\"$ISS\"}"
phase team-onboarding "{\"apply\":true,\"team\":\"ergon\",\"cluster\":\"bento\",\"oidc_discovery_url\":\"$ISS\"}"
# sero's own eso-install phase can't run from its pod (its service account may not install
# a chart elsewhere); install the same pinned chart from here.
helm_repo external-secrets https://charts.external-secrets.io
helm upgrade --install external-secrets $ESO_REF --version 2.6.0 --namespace external-secrets \
  --create-namespace --set installCRDs=true --wait --timeout 5m >/dev/null && echo "eso: installed"
kubectl label namespace external-secrets sero.dev/eso=true --overwrite >/dev/null
kubectl create ns demo --dry-run=client -o yaml | kubectl apply -f - >/dev/null
phase app-onboarding '{"apply":true,"team":"home","app":"demo","cluster":"bento","k8s_namespace":"demo"}'
STORE=$(kubectl get clustersecretstore -o name | grep sero-home-demo- | head -1 | cut -d/ -f2)
curl -s -H "$H" -H 'Content-Type: application/json' $U/namespaces/home/secrets \
  -d '{"path":"apps/demo/creds","env":"dev","values":{"greeting":"hello from bento"},"apply":true}' | jq -c '{applied, action}'
cat <<Y | kubectl apply -f - | grep -v unchanged || true
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata: {name: demo-creds, namespace: demo}
spec:
  refreshInterval: 1m
  secretStoreRef: {kind: ClusterSecretStore, name: $STORE}
  target: {name: demo-creds}
  dataFrom:
    - extract: {key: apps/demo/creds}
Y
for i in $(seq 1 20); do kubectl -n demo get secret demo-creds >/dev/null 2>&1 && break; sleep 3; done
