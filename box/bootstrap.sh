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
step() { echo "=== phase $1 $(date -u +%T)"; bash /root/kit/phases/$1*.sh; }
step 30; step 40; step 50; step 55; step 60; step 65; step 70; step 90
echo "=== bootstrap done $(date -u +%T)"
