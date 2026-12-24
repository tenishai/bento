# Runs in the bootstrap Job on every boot. Each phase checks before it creates, so a
# finished install makes this a no-op apart from unsealing OpenBao.
set -eu
S=/state   # a PVC: what must outlive the Job's pod
mkdir -p $S/cabal
ln -sfn $S/cabal /root/.cabal
ln -sf $S/bao-init.json /root/.bao-init.json
# cabal's generated secret and patched config: generate once, then reuse (a new Fernet key
# would orphan cabal's encrypted store).
[ -d $S/cabal-k8s ] || cp -a /root/cabal/k8s $S/cabal-k8s
rm -rf /root/cabal/k8s && ln -s $S/cabal-k8s /root/cabal/k8s
if [ -n "${CONFIG:-}" ]; then
  # The install log, on the host too; the last ten are kept.
  L=/config/logs/install-$(date -u +%Y%m%d-%H%M%S).log
  exec > >(tee -a "$L") 2>&1
  ls -1t /config/logs/install-*.log | tail -n +11 | xargs -r rm -f
  chown "$PUID:$PGID" "$L"
fi
. /root/kit/env.sh; model_check   # fail early, with a reason, on a model setting that cannot work
# Each line carries its phase's number, because the lanes below write to one log.
set -o pipefail
step() {
  echo "=== phase $1 $(date -u +%T)"
  if bash /root/kit/phases/$1*.sh 2>&1 | sed -u "s/^/[$1] /"; then echo "=== phase $1 done $(date -u +%T)"
  else echo "=== phase $1 FAILED $(date -u +%T)"; return 1; fi
}
# The three lanes run side by side. The rooms lane needs three things from the others: phase 70 waits
# for bab's Secret, which phase 60 makes in the permissions lane, and, before it makes onigiri, for
# External Secrets, which phase 55 installs in the secrets lane; phase 85 waits for sero's namespace,
# which phase 50 makes first thing in the secrets lane. Every lane
# is waited for even when another has failed: the pod's exit would kill it halfway, and phase 50
# must not stop between creating OpenBao's key and saving it.
( step 30; step 40; step 45; step 65; step 70; step 80; step 85 ) & ROOMS=$!
( step 50; step 55 ) & SECRETS=$!
( step 60 ) & PERMISSIONS=$!
FAILED=
for lane in $ROOMS $SECRETS $PERMISSIONS; do wait $lane || FAILED=1; done
[ -z "$FAILED" ] || { echo "=== bootstrap FAILED $(date -u +%T): see the phase marked FAILED above"; exit 1; }
step 90
echo "=== bootstrap done $(date -u +%T)"
