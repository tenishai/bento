# The tool and model gateway: agentgateway, standalone. One process and one file. kobo writes the file
# (as a Secret here) from the servers an admin connects and the access each agent is granted,
# and the gateway re-reads it when it changes. An agent is known by its own service-account
# token; a connected server is reached through bab, which adds the credential, so the gateway
# holds none.
# Models: the same file names the models, one key per agent and each key's monthly limit;
# the request log and the counts are kept on the gateway's own volume.
. /root/kit/env.sh; set -eu
kubectl create ns agentgateway --dry-run=client -o yaml | kubectl apply -f - >/dev/null
# The keys this cluster signs service-account tokens with. Read again on every boot.
kubectl get --raw /openid/v1/jwks > /tmp/agw-jwks.json
kubectl -n agentgateway create configmap agentgateway-jwks --from-file=jwks.json=/tmp/agw-jwks.json --dry-run=client -o yaml | kubectl apply -f - >/dev/null
# Until kobo writes its own: a config that offers nobody anything.
kubectl -n agentgateway get secret agentgateway-config >/dev/null 2>&1 \
  || kubectl -n agentgateway create secret generic agentgateway-config --from-file=config.yaml=$KIT/overlays/agentgateway/config-empty.yaml >/dev/null
kubectl apply -f $KIT/overlays/agentgateway/agentgateway.yaml | grep -v unchanged || true
kubectl -n agentgateway rollout status deploy/agentgateway --timeout=180s
