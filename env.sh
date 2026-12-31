# Settings for a home install. Everything else is derived.
# The model. MODEL_ID is a litellm route, provider/model: openai/<name> for a self-hosted
# OpenAI-style server at MODEL_BASE (llama.cpp, vLLM, Ollama /v1), or anthropic/<model>,
# openrouter/<model> with MODEL_API_KEY. A name without one of those prefixes
# (gemma-4-26b-a4b, Qwen/Qwen3-8B) is a self-hosted server's: openai/ is added. gemini/ is
# recognized only to be refused (model_check): kobo doesn't take Gemini.
export MODEL_ID=${MODEL_ID:-} MODEL_BASE=${MODEL_BASE:-} MODEL_API_KEY=${MODEL_API_KEY:-}
case ${MODEL_ID%%/*} in ""|openai|anthropic|openrouter|gemini) ;; *) MODEL_ID=openai/$MODEL_ID ;; esac
export MODEL_PROVIDER=${MODEL_ID%%/*}
# The variable litellm reads the key from, in the agents (daedalus calls litellm with no key).
case $MODEL_PROVIDER in
  openai) MODEL_KEY_ENV=OPENAI_API_KEY ;; anthropic) MODEL_KEY_ENV=ANTHROPIC_API_KEY ;;
  openrouter) MODEL_KEY_ENV=OPENROUTER_API_KEY ;;
esac
export MODEL_KEY_ENV=${MODEL_KEY_ENV:-}
# The same model as the room's setup form takes it (phase 70 answers the form with these):
# the place, its address and the model's name. Empty SETUP_PLACE: the form is left for a person.
SETUP_MODEL=${MODEL_ID#*/} SETUP_PLACE= SETUP_ADDRESS=
case $MODEL_PROVIDER in
  anthropic) SETUP_PLACE=anthropic SETUP_ADDRESS=https://api.anthropic.com ;;
  openrouter) SETUP_PLACE=other SETUP_ADDRESS=https://openrouter.ai/api ;;
  openai) if [ -n "$MODEL_BASE" ]; then SETUP_PLACE=other SETUP_ADDRESS=$MODEL_BASE; else SETUP_PLACE=openai SETUP_ADDRESS=https://api.openai.com; fi ;;
esac
export SETUP_MODEL SETUP_PLACE SETUP_ADDRESS
model_check() {
  [ -n "$MODEL_ID" ] || { echo "model: none set; the room asks for it on its first page"; return 0; }
  [ "$MODEL_PROVIDER" != gemini ] || { echo "model: $MODEL_ID isn't supported: kobo doesn't take Gemini. Use it through OpenRouter (openrouter/google/<model>)"; return 1; }
  [ "$MODEL_PROVIDER" = openai ] && [ -n "$MODEL_BASE$MODEL_API_KEY" ] && return 0
  [ "$MODEL_PROVIDER" != openai ] && [ -n "$MODEL_API_KEY" ] && return 0
  if [ "$MODEL_PROVIDER" = openai ]; then echo "model: $MODEL_ID needs MODEL_BASE (a self-hosted server) or MODEL_API_KEY (OpenAI)"
  else echo "model: $MODEL_ID needs MODEL_API_KEY"; fi
  return 1
}
export HOME_EMAIL=${HOME_EMAIL:-admin@home.lan}                 # the one person this install trusts
export ADMIN_EMAIL=${ADMIN_EMAIL:-admin@tenish.ai}             # kobo's sign-in account (box with ROOM_URL); a login name, no mail is sent
export ADMIN_PASSWORD=${ADMIN_PASSWORD:-}                       # its password; there is no default
export CABAL_TAG=v0.10.0 TECHNE_TAG=v0.22.0 SERO_TAG=v0.1.6
# cabal, techne, daedalus and gojira install from PyPI at these versions (suite/Dockerfile).
export BAB_TAG=v0.4.56 KOBO_TAG=v0.3.138 DAEDALUS_TAG=v0.19.1 GOJIRA_TAG=v1.10.6 ERGON_TAG=v0.6.0
export OPENBAO_CHART=0.28.4 HELM_VERSION=v3.19.0
export PATH=/opt/helm3:/root/.local/bin:$PATH
export GIT_TERMINAL_PROMPT=0
export CABAL_DISPATCH_TIMEOUT_S=300   # cbl waits twice this for a federated dispatch
export KIT=/root/kit
export SAMPLE_AGENT=onigiri   # the concierge a box gets when kobo takes the model in its settings (phase 70)
clone() { [ -d /root/$1 ] || git -c advice.detachedHead=false clone -q --depth 1 --branch "$2" https://github.com/tenishai/$1 /root/$1; git -C /root/$1 log -1 --format="$1 %h %cs"; }
pf() { pkill -f "port-forward -n $1 svc/$2 " 2>/dev/null || true; nohup kubectl port-forward -n $1 svc/$2 $3 >/tmp/pf-$2.log 2>&1 & sleep 3; }
rand() { head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32; }
# In the box (box/), charts are baked in at /charts and nothing is fetched.
if [ -d /charts ]; then
  OPENBAO_REF=/charts/openbao-$OPENBAO_CHART.tgz; ESO_REF=/charts/external-secrets-2.6.0.tgz; helm_repo() { :; }
else
  OPENBAO_REF=openbao/openbao; ESO_REF=external-secrets/external-secrets; helm_repo() { helm repo add "$1" "$2" >/dev/null 2>&1; helm repo update >/dev/null; }
fi
# Chat (phase 80) is on when CHAT_URL is an address it can have: with sign-in, https on ROOM_URL's own
# host (the box's certificate names that one); with none, this machine by name, as kobo's MCP server.
# Says why when it isn't; the room starts either way.
chat_on() {
  CHAT_URL=${CHAT_URL:-}; CHAT_URL=${CHAT_URL%/}
  [ -n "$CHAT_URL" ] || return 1
  local why= h=${CHAT_URL#*://} r=${ROOM_URL:-}; r=${r#*://}; r=${r%/}
  if [ -n "$r" ]; then
    case $CHAT_URL in https://*) ;; *) why="must start with https:// when ROOM_URL is set" ;; esac
    [ "${h%%:*}" = "${r%%:*}" ] || why=${why:-"must have the host ROOM_URL has, ${r%%:*}"}
    [ "$h" != "$r" ] || why="is ROOM_URL itself; Chat needs a port of its own"
  else case $CHAT_URL in http://127.0.0.1:*|http://localhost:*) ;; *) why="must be http://127.0.0.1:<port> without ROOM_URL" ;; esac; fi
  case $h in *[!A-Za-z0-9.:-]*) why="must be an address and a port, nothing after it" ;; *:*[0-9]) ;; *) why=${why:-"needs a port"} ;; esac
  [ -z "$why" ] || { echo "Chat is off: CHAT_URL ($CHAT_URL) $why"; return 1; }
}
# Made once: Chat's own key, its secret at Dex, and the key Dex seals its session cookie with.
chat_keys() {
  kubectl create ns open-webui --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n open-webui get secret chat-keys >/dev/null 2>&1 || kubectl -n open-webui create secret generic chat-keys \
    --from-literal=WEBUI_SECRET_KEY="$(rand)" --from-literal=OAUTH_CLIENT_SECRET="$(rand)" --from-literal=DEX_COOKIE_KEY="$(openssl rand -hex 16)" >/dev/null
}
# The Work link in kobo's sidebar, for a Work page served somewhere else (ergon's). kobo refuses to
# start on an address it can't use, so a bad one is dropped here.
work_on() {
  WORK_URL=${WORK_URL:-}
  [ -n "$WORK_URL" ] || return 1
  # grep checks line by line, so a line break is made a space, which no address may hold.
  local port='[0-9]{1,4}|[1-5][0-9]{4}|6[0-4][0-9]{3}|65[0-4][0-9]{2}|655[0-2][0-9]|6553[0-5]'
  printf '%s' "$WORK_URL" | tr '\n' ' ' | grep -qxE "https?://[A-Za-z0-9][A-Za-z0-9.-]*(:($port))?(/[A-Za-z0-9._/-]*)?(#[A-Za-z0-9._/-]*)?" && return 0
  echo "No Work link: WORK_URL ($WORK_URL) must be like https://192.168.1.20:8445/work"; return 1
}
# ergon's setup helper (phase 85) is on with Chat, unless ERGON_SETUP=off. ergon itself is a separate
# install, made from the helper's page.
export ERGON_IMAGE=${ERGON_IMAGE:-ghcr.io/tenishai/ergon:$ERGON_TAG}
setup_on() { [ "${ERGON_SETUP:-on}" != off ] && chat_on >/dev/null; }
# ergon is installed here. Turning its setup page off leaves it its sign-in, its address and its tools in Chat.
ergon_in() { kubectl -n ergon get svc ergon-serve >/dev/null 2>&1; }
# kubectl apply that prints only what changed, and fails when kubectl does.
# A plain `kubectl apply` is fine too; piping one through grep with `|| true` hides its failure.
applied() { local out; out=$(kubectl apply "$@") || return 1; printf '%s\n' "$out" | grep -v unchanged || true; }
# Made once: ergon's secret at Dex, the helper's keys, and the token ergon's own page and tools take.
ergon_keys() {
  # Made only when missing: applying it bare would take off the labels cluster-scoped.yaml gives `ergon`,
  # and with them its Pod Security level.
  local n; for n in ergon-setup ergon; do kubectl get ns $n >/dev/null 2>&1 || kubectl create ns $n >/dev/null || return 1; done
  kubectl -n ergon-setup get secret ergon-setup-oidc >/dev/null 2>&1 || kubectl -n ergon-setup create secret generic ergon-setup-oidc --from-literal=client-secret="$(rand)" >/dev/null
  kubectl -n ergon-setup get secret ergon-setup-keys >/dev/null 2>&1 || kubectl -n ergon-setup create secret generic ergon-setup-keys \
    --from-literal=token="$(rand)" --from-literal=session="$(openssl rand -hex 32)" --from-literal=model="$(rand)" >/dev/null
  kubectl -n ergon get secret ergon-serve >/dev/null 2>&1 || kubectl -n ergon create secret generic ergon-serve --from-literal=token="$(rand)" >/dev/null
}
# kobo's API for the phases. With sign-in (phase 65 stored ROOM_URL) the calls go through Traefik
# at the box's address with a session from Dex's password form; without it, a port-forward.
kobo_api() {
  KJ=/tmp/kobo.jar; rm -f $KJ
  KOBO=$(kubectl -n kobo get secret kobo-sign-in -o jsonpath='{.data.ROOM_URL}' 2>/dev/null | base64 -d || true)
  if [ -z "$KOBO" ]; then pf kobo kobo 8082:80; KOBO=http://127.0.0.1:8082; KHP=; return 0; fi
  KHP=${KOBO#https://}; KHP=${KHP%%/*}; case $KHP in *:*) ;; *) KHP=$KHP:443;; esac
  kubectl -n kobo get configmap bento-ca -o jsonpath='{.data.ca\.crt}' > /tmp/bento-ca.crt
  local i page action em pw
  for i in $(seq 1 30); do kc -o /dev/null -f "$KOBO/api/healthz" && break; sleep 3; done
  em=$(kubectl -n kobo get secret kobo-sign-in -o jsonpath='{.data.ADMIN_EMAIL}' | base64 -d)
  pw=$(kubectl -n kobo get secret kobo-sign-in -o jsonpath='{.data.ADMIN_PASSWORD}' | base64 -d)
  page=$(kc -L "$KOBO/auth/login")
  action=$(echo "$page" | grep -o 'action="[^"]*"' | head -1 | sed -e 's/^action="//' -e 's/"$//' -e 's/&amp;/\&/g')
  [ -n "$action" ] || { echo "kobo sign-in: no login form from Dex"; return 1; }
  kc -L -o /dev/null --data-urlencode "login=$em" --data-urlencode "password=$pw" "$KOBO$action"
  [ "$(kc -o /dev/null -w '%{http_code}' "$KOBO/api/agents")" = 200 ] || { echo "kobo sign-in failed"; return 1; }
}
kc() {
  if [ -z "${KHP:-}" ]; then curl -s "$@"; return; fi
  curl -s --cacert /tmp/bento-ca.crt --connect-to "$KHP:traefik.kube-system.svc.cluster.local:443" \
    -b $KJ -c $KJ -H "Origin: $KOBO" "$@"
}

# The operator login to cabal, in /root/.cabal/token: phase 30 at each start, and box/renew-login.sh
# every hour. It lasts 30 days (overlays/cabal/patch-config.py) and is renewed about weekly. cabal
# can't renew one it refuses (it ended while the machine slept, say): that takes a login code, which
# cabal writes to its log when it starts, good once and for five minutes. With no code that works,
# cabal is restarted for one, and tasks running then are cut off.
login_state() {   # what cabal says to the login: 200, 401, or 000 when it doesn't answer
  local s i; [ -s /root/.cabal/token ] || { echo 401; return; }
  for i in 1 2 3 4 5; do
    s=$(printf 'Authorization: Bearer %s' "$(cat /root/.cabal/token)" | curl -s -m 10 -o /dev/null -w '%{http_code}' -H @- "$CABAL_URL/admin/agents" || true)
    [ "$s" = 000 ] || break; sleep 3
  done; echo "$s"
}
login_left() {   # seconds left on the login
  python3 -c 'import base64, json, time
b = open("/root/.cabal/token").read().split(".")[1]
print(int(json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))["exp"] - time.time()))'
}
code_login() {
  local code; code=$(kubectl -n cabal logs deploy/cabal-core -c cabal-core 2>/dev/null | grep 'cabal.bootstrap_code' | tail -1 | sed -E 's/.*code=([A-Za-z0-9_-]+).*/\1/' || true)
  [ -n "$code" ] && cbl login --code "$code" >/dev/null 2>&1
}
cabal_login() (   # a subshell: leaving it lets go of the lock
  exec 9>/root/.cabal/login.lock; flock 9   # phase 30 and the hourly job can meet while the box starts
  s=$(login_state)
  case $s in
    200) [ "$(login_left)" -lt $((23 * 86400)) ] || exit 0
      cbl token renew >/dev/null || exit 1
      echo "cabal login: renewed" ;;
    401) if ! code_login; then
        echo "cabal login: none that works; restarting cabal for a new code"
        kubectl -n cabal rollout restart deploy/cabal-core >/dev/null
        kubectl -n cabal rollout status deploy/cabal-core --timeout=240s || exit 1
        [ "$CABAL_URL" != http://127.0.0.1:7400 ] || pf cabal cabal-core 7400:7400 9>&-   # it outlives this, so not with the lock
        code_login || { echo "cabal login: FAILED"; exit 1; }
      fi
      echo "cabal login: ok" ;;
    *) echo "cabal login: cabal doesn't answer ($s)"; exit 1 ;;
  esac
)

# The box's address changes when Docker gives a new container another one. sero's and ergon's
# network rules name the API server by address, so put the current one in before anything needs it.
api_moved() {
  local ns name fix api
  api=$(kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].addresses[0].ip}:{.subsets[0].ports[0].port}' 2>/dev/null)
  case $api in *.*:*) ;; *) echo "can't read the API server's address"; return 0 ;; esac
  for ns in sero ergon ergon-runners; do
    kubectl -n $ns get networkpolicy -o json 2>/dev/null | jq -r --arg ip "${api%:*}/32" --argjson port "${api##*:}" '
      .items[] | . as $p
      | [ .spec.egress // [] | to_entries[] | .key as $r | select(any(.value.ports[]?; .port == $port))
          | .value.to // [] | to_entries[] | select((.value.ipBlock.cidr // "") | endswith("/32")) | select(.value.ipBlock.cidr != $ip)
          | {op: "replace", path: "/spec/egress/\($r)/to/\(.key)/ipBlock/cidr", value: $ip} ]
      | select(length > 0) | "\($p.metadata.name) \(tojson)"' | while read -r name fix; do
        kubectl -n $ns patch networkpolicy "$name" --type=json -p "$fix" || exit 1
      done || return 1
  done
}
