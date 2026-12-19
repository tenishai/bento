. /root/kit/env.sh; set -eu
clone bab $BAB_TAG
rm -rf /root/bab/k8s/overlays/home; mkdir -p /root/bab/k8s/overlays; cp -r $KIT/overlays/bab /root/bab/k8s/overlays/home
sed -i -e "s/BAB_TAG/$BAB_TAG/" -e "s/HOME_EMAIL/$HOME_EMAIL/" /root/bab/k8s/overlays/home/bab.yaml
kubectl create ns bab --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl label namespace bab sero.dev/caller=true --overwrite >/dev/null   # sero admits callers by this label
if ! kubectl -n bab get secret bab-secrets >/dev/null 2>&1; then
  PW=$(rand); FGA=$(rand)
  kubectl -n bab create secret generic postgres-secret --from-literal=password=$PW >/dev/null
  kubectl -n bab create secret generic openfga-secrets --from-literal=OPENFGA_DATASTORE_URI="postgres://bab:$PW@postgres:5432/openfga?sslmode=disable" --from-literal=OPENFGA_AUTHN_PRESHARED_KEYS=$FGA >/dev/null
  kubectl -n bab create secret generic bab-secrets --from-literal=BAB_DATABASE_URL="postgresql+psycopg://bab:$PW@postgres:5432/bab" --from-literal=BAB_FGA_TOKEN=$FGA --from-literal=BAB_CONSOLE_TOKEN=$(rand) >/dev/null
  unset PW FGA
fi
kubectl apply -f /root/bab/k8s/cluster/tokenreview.yaml | grep -v unchanged || true
kubectl apply -k /root/bab/k8s/overlays/home | grep -v unchanged || true
kubectl -n bab rollout status sts/postgres --timeout=240s
kubectl -n bab rollout status deploy/openfga --timeout=240s
kubectl -n bab rollout status deploy/bab --timeout=300s
