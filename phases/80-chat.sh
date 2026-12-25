# Chat: Open WebUI, for making and running agents by talking. On when the box is given CHAT_URL
# (chat_on in env.sh); without it the app goes and its data stays.
. /root/kit/env.sh; set -eu
N=open-webui
if ! chat_on; then
  if kubectl -n $N get deploy chat >/dev/null 2>&1; then
    # First its right to read the room's models and their keys: once the Deployment is gone, no
    # later start comes back here.
    kubectl -n agentgateway delete rolebinding/chat-room-models role/chat-room-models --ignore-not-found >/dev/null
    kubectl -n $N delete deploy/chat svc/chat ingressroute/chat middleware/chat-person secret/chat-env --ignore-not-found >/dev/null
    echo "Chat turned off; its conversations are kept"
  fi
  exit 0
fi
chat_keys
SETUP=off TOOLS='"server:mcp:kobo"'
if setup_on; then ergon_keys; SETUP=on TOOLS="$TOOLS, \"server:mcp:ergon-setup\", \"server:mcp:ergon\""
elif ergon_in; then SETUP=ergon TOOLS="$TOOLS, \"server:mcp:ergon\""; fi
# What onigiri is told: about ergon too, when it can be set up here.
cat $KIT/overlays/chat/onigiri.md $([ $SETUP != on ] || echo $KIT/overlays/ergon/onigiri.md) > /tmp/onigiri.md
k() { kubectl -n $N get secret chat-keys -o jsonpath="{.data.$1}" | base64 -d; }
# 1. Settings. What a person changes in Chat's own admin pages is kept in its database and wins.
# Follow-up suggestions and tags are off: each is one more call to the model after every answer, and
# on a small model that takes one at a time the next answer waits for them.
# Open WebUI's release notes don't open by themselves: they are about its versions, not the box's.
{
  cat <<Y
WEBUI_URL=$CHAT_URL
WEBUI_SECRET_KEY=$(k WEBUI_SECRET_KEY)
ENABLE_SIGNUP=false
DEFAULT_USER_ROLE=admin
OPENAI_API_BASE_URLS=http://127.0.0.1:9099/v1
OPENAI_API_KEYS=door
ENABLE_OLLAMA_API=false
REDIS_URL=redis://127.0.0.1:6379/0
DEFAULT_MODELS=onigiri
ENABLE_FOLLOW_UP_GENERATION=false
ENABLE_TAGS_GENERATION=false
DEFAULT_PROMPT_SUGGESTIONS=[{"title": ["What can you do", "in this room?"], "content": "What can you do in this room?"}, {"title": ["Who is here", "and what are they for?"], "content": "Which agents are in the room, and what is each one for?"}, {"title": ["Make me an agent", "for a job I have"], "content": "I'd like a new agent. Help me set it up."}]
DEFAULT_MODEL_METADATA={"toolIds": [$TOOLS]}
DEFAULT_MODEL_PARAMS={"function_calling": "native"}
BYPASS_EMBEDDING_AND_RETRIEVAL=true
OFFLINE_MODE=true
DEFAULT_INTERFACE_SETTINGS={"showChangelog": false}
Y
  if [ -n "${ROOM_URL:-}" ]; then
    # The same Dex account as kobo. Logging out of kobo ends Chat's session too. The account is made
    # at the start (no password opens it): with none, Chat shows its welcome page, not the sign-in.
    cat <<Y
CORS_ALLOW_ORIGIN=$CHAT_URL
ENABLE_LOGIN_FORM=false
ENABLE_PASSWORD_AUTH=false
WEBUI_ADMIN_EMAIL=$ADMIN_EMAIL
WEBUI_ADMIN_PASSWORD=$(k WEBUI_SECRET_KEY | sha256sum | cut -c1-32)
ENABLE_OAUTH_SIGNUP=true
OAUTH_MERGE_ACCOUNTS_BY_EMAIL=true
OAUTH_AUTO_REDIRECT=true
OAUTH_PROVIDER_NAME=kobo
OAUTH_CLIENT_ID=open-webui
OAUTH_CLIENT_SECRET=$(k OAUTH_CLIENT_SECRET)
OPENID_PROVIDER_URL=${ROOM_URL%/}/dex/.well-known/openid-configuration
ENABLE_OAUTH_BACKCHANNEL_LOGOUT=true
WEBUI_AUTH_SIGNOUT_REDIRECT_URL=$CHAT_URL/
SSL_CERT_FILE=/ca/bundle.pem
REQUESTS_CA_BUNDLE=/ca/bundle.pem
AIOHTTP_CLIENT_SSL_CERT_FILE=/ca/bundle.pem
Y
  else
    # No sign-in: Traefik names the one person, by the account sign-in would use, so turning
    # ROOM_URL on later finds the same conversations. The name shown is the one kobo has for them.
    P=${CHAT_URL##*:}
    cat <<Y
CORS_ALLOW_ORIGIN=http://127.0.0.1:$P;http://localhost:$P
WEBUI_AUTH_TRUSTED_EMAIL_HEADER=X-Bento-Person
WEBUI_AUTH_TRUSTED_NAME_HEADER=X-Bento-Name
Y
    [ $SETUP != on ] || echo "ERGON_SETUP_TOKEN=$(kubectl -n ergon-setup get secret ergon-setup-keys -o jsonpath='{.data.token}' | base64 -d)"
    [ $SETUP = off ] || echo "ERGON_SERVE_TOKEN=$(kubectl -n ergon get secret ergon-serve -o jsonpath='{.data.token}' | base64 -d)"
  fi
} > /tmp/chat.env
kubectl -n $N create secret generic chat-env --from-env-file=/tmp/chat.env --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl -n $N create configmap chat-door --from-file=$KIT/overlays/chat/door.py --from-file=/tmp/onigiri.md --dry-run=client -o yaml | kubectl apply -f - >/dev/null
if [ -n "${ROOM_URL:-}" ]; then
  LOCAL=0 MCP="${ROOM_URL%/}/mcp" AUTH=oauth_2.1
  kubectl -n $N create configmap bento-ca --from-file=bundle.pem=/state/tls/bundle.pem --dry-run=client -o yaml | kubectl apply -f - >/dev/null
else LOCAL=1 MCP=http://127.0.0.1:9099/mcp AUTH=none; fi
# 2. The app. The hash restarts it when a setting, the door or the box's certificate changes.
SUM=$(cat /tmp/chat.env $KIT/overlays/chat/door.py /tmp/onigiri.md $([ $LOCAL = 1 ] || echo /state/tls/bundle.pem) | sha256sum | cut -c1-16); rm -f /tmp/chat.env
sed -e "s/@SETTINGS@/$SUM/" -e "s/@LOCAL_MCP@/$LOCAL/" -e "s|@ROOM@|${ROOM_URL:-kobo (http://127.0.0.1:8080 unless you changed the port)}|" $KIT/overlays/chat/chat.yaml | applied -f -
# 3. Its route. With no sign-in it answers this machine's names only, as kobo's MCP server does.
if [ $LOCAL = 1 ]; then
  applied -f - <<Y
apiVersion: traefik.io/v1alpha1
kind: Middleware
metadata: {name: chat-person, namespace: $N}
spec: {headers: {customRequestHeaders: {X-Bento-Person: "$ADMIN_EMAIL", X-Bento-Name: "$HOME_EMAIL"}}}
---
apiVersion: traefik.io/v1alpha1
kind: IngressRoute
metadata: {name: chat, namespace: $N}
spec:
  entryPoints: [chat]
  routes:
    - {kind: Rule, match: "Host(\`127.0.0.1\`) || Host(\`localhost\`)", middlewares: [{name: chat-person}], services: [{name: chat, port: 80}]}
Y
else
  # Made anew: a route from before sign-in was on has no TLS and names a person.
  kubectl -n $N delete ingressroute/chat middleware/chat-person --ignore-not-found >/dev/null
  kubectl apply -f - <<Y
apiVersion: traefik.io/v1alpha1
kind: IngressRoute
metadata: {name: chat, namespace: $N}
spec:
  entryPoints: [chat]
  routes: [{kind: Rule, match: "PathPrefix(\`/\`)", services: [{name: chat, port: 80}]}]
  tls: {}
Y
fi
kubectl -n $N rollout status deploy/chat --timeout=420s
# 4. kobo's tools, and ergon's, each once per address and way of signing in: what a person changed on
# one stays when only the other's settings change.
PARTS=
[ "$(cat /state/chat-kobo 2>/dev/null)" = "$CHAT_URL $MCP $AUTH" ] || PARTS=kobo
[ "$(cat /state/chat-ergon 2>/dev/null || echo "$AUTH off")" = "$AUTH $SETUP" ] || PARTS="${PARTS:+$PARTS,}ergon"
if [ -n "$PARTS" ]; then
  kubectl -n $N exec -i deploy/chat -c open-webui -- sh -c 'cd /app/backend && PYTHONPATH=. python - "$@"' sh \
    "$CHAT_URL" "$MCP" "$AUTH" "$SETUP" "$PARTS" < $KIT/overlays/chat/connect.py 2>/tmp/connect.err | grep '^Chat is connected' \
    || { tail -15 /tmp/connect.err; echo "Chat could not be connected to $PARTS"; exit 1; }
  echo "$CHAT_URL $MCP $AUTH" > /state/chat-kobo; echo "$AUTH $SETUP" > /state/chat-ergon
fi
echo "Chat: $CHAT_URL"
