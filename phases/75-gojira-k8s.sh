# gojira's `kubernetes` target: kobo's folder hook deploys agents, no hand-written Deployment.
# Run by phase 70, after kobo's PVC exists and before the first agent is created.
. /root/kit/env.sh; set -eu
PVC=kobo-data; [ -n "${CONFIG:-}" ] && PVC=kobo-home   # kobo's rooms (phase 70)
# The agents call the model through litellm in daedalus: the key goes in the variable litellm reads
# for the provider ("none" for a server that takes no key), and a self-hosted server's address in
# OPENAI_API_BASE.
AGENT_ENV='{}'; [ "$MODEL_PROVIDER" = openai ] && [ -n "$MODEL_BASE" ] && AGENT_ENV="{\"OPENAI_API_BASE\": \"$MODEL_BASE\"}"
OLD=$(kubectl -n kobo get secret model-key -o json 2>/dev/null | jq -c .data || true)
printf '%s' "${MODEL_API_KEY:-none}" > /tmp/model-key
kubectl -n kobo create secret generic model-key --from-file=$MODEL_KEY_ENV=/tmp/model-key --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f /tmp/model-key
NEW=$(kubectl -n kobo get secret model-key -o json | jq -c .data)
sed -e "s#@AGENT_ENV@#$AGENT_ENV#" -e "s#kobo-data#$PVC#g" $KIT/overlays/gojira-k8s/gojira-k8s.yaml | kubectl apply -f - | grep -v unchanged || true
kubectl -n kobo rollout status deploy/gojira-k8s --timeout=180s
# Agents deployed before a switch of volume still mount the old one: point them at kobo's.
for d in $(kubectl -n kobo get deploy -l gojira.dev/agent -o jsonpath='{range .items[*]}{.metadata.name}={.spec.template.spec.volumes[0].persistentVolumeClaim.claimName}{"\n"}{end}'); do
  [ "${d#*=}" = "$PVC" ] || kubectl -n kobo patch deploy "${d%%=*}" --type=json \
    -p "[{\"op\":\"replace\",\"path\":\"/spec/template/spec/volumes/0/persistentVolumeClaim/claimName\",\"value\":\"$PVC\"}]"
done
# gojira-k8s redeploys every agent when it starts, so a new model setting reaches them. A new
# key alone doesn't restart it: restart the agents so they read it.
[ -n "$OLD" ] && [ "$OLD" != "$NEW" ] && kubectl -n kobo rollout restart deploy -l gojira.dev/agent >/dev/null || true
