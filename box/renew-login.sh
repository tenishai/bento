# Runs every hour (the kobo-token-renew CronJob): keeps the box's login to cabal alive, and gives
# kobo the new one when it changes.
set -eu
ln -sfn /state/cabal /root/.cabal
. /root/kit/env.sh
# Before the first install gets this far there is nothing to keep: phases 30 and 70 do both jobs.
[ -s /root/.cabal/token ] && kubectl -n kobo get secret kobo-cabal >/dev/null 2>&1 || { echo "not installed yet"; exit 0; }
# While the box starts, cabal comes up after this does. Outside the lock, so phase 30 can go first.
kubectl -n cabal rollout status deploy/cabal-core --timeout=300s >/dev/null
export CABAL_URL=http://cabal-core.cabal.svc.cluster.local:7400
cabal_login
[ "$(kubectl -n kobo get secret kobo-cabal -o jsonpath='{.data.CABAL_OPERATOR_TOKEN}' | base64 -d)" != "$(cat /root/.cabal/token)" ] || exit 0
kubectl -n kobo create secret generic kobo-cabal --from-file=CABAL_OPERATOR_TOKEN=/root/.cabal/token \
  --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl -n kobo rollout restart deploy/kobo >/dev/null
kubectl -n kobo rollout status deploy/kobo --timeout=300s
echo "kobo has the new login"
