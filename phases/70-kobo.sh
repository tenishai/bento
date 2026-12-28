. /root/kit/env.sh; set -eu
clone kobo $KOBO_TAG
O=/root/kobo/k8s/overlays/home; rm -rf $O; cp -r $KIT/overlays/kobo $O
sed -i "s/KOBO_TAG/$KOBO_TAG/" $O/kustomization.yaml
sed -i "s/DAEDALUS_TAG/$DAEDALUS_TAG/" $O/config.yaml $O/org.yaml
sed -i "s/HOME_EMAIL/$HOME_EMAIL/" $O/config.yaml
# The links in kobo's sidebar: Chat when it is on; Work when the setup page is on, ergon is installed
# or WORK_URL names a page.
LINKS= MCP= END=
CHAT=; if chat_on; then CHAT=1 LINKS="{label: Chat, url: \"$CHAT_URL/\", icon: chat}"; fi
# The room's own Work page, or first its setup page (phase 85), when no other address is given.
if [ -z "${WORK_URL:-}" ] && { setup_on || ergon_in; }; then LINKS="${LINKS:+$LINKS, }{label: Work, url: \"/work\", icon: work}"
elif work_on; then LINKS="${LINKS:+$LINKS, }{label: Work, url: \"$WORK_URL\", icon: work}"; fi
if [ -n "${ROOM_URL:-}" ]; then
  # Sign-in (phase 65): Dex's one account is the room's operator, and the admin panel is theirs.
  ROOM_URL=${ROOM_URL%/}
  sed -i '/^allow_unauthenticated:/d' $O/config.yaml
  if [ -n "$CHAT" ]; then
    # Logging out of kobo ends Dex's session, and with it Chat's. Chat's connection to kobo's MCP
    # server comes back to Chat's address; claude.ai's is the one kobo allows when none are listed.
    END="end_provider_session: true, "
    MCP="redirect_hosts: [\"claude.ai/api/mcp/auth_callback\", \"$(echo "${CHAT_URL#https://}" | tr A-Z a-z)\"]"
  fi
  cat >> $O/config.yaml <<Y
sign_in: {${END}issuer: "$ROOM_URL/dex", client_id: kobo, room_url: "$ROOM_URL", provider: tenish}
operators: ["$ADMIN_EMAIL"]
Y
  cat $O/patch-sign-in.yaml >> $O/kustomization.yaml
fi
kubectl create ns kobo --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl label namespace kobo sero.dev/caller=true --overwrite >/dev/null   # sero admits callers by this label
# bab's console token, for the room's calls to it. bab installs beside this phase: wait for its Secret.
for i in $(seq 1 60); do kubectl -n bab get secret bab-secrets >/dev/null 2>&1 && break; sleep 3; done
kubectl -n bab get secret bab-secrets -o jsonpath='{.data.BAB_CONSOLE_TOKEN}' | base64 -d > /tmp/kobo-bab-token
kubectl -n kobo create secret generic kobo-bab --from-file=KOBO_BAB_TOKEN=/tmp/kobo-bab-token --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f /tmp/kobo-bab-token
if [ -n "${CONFIG:-}" ]; then
  # Host folder (box/entrypoint.sh): kobo's data in /config/kobo, kobo running as PUID:PGID.
  sed -e "s/@PUID@/$PUID/g" -e "s/@PGID@/$PGID/g" $O/patch-config-host.yaml >> $O/kustomization.yaml
  applied -f $KIT/overlays/kobo/config-host.yaml
  # A box that ran without the folder has its rooms in the kobo-data volume: copy them over once.
  if [ ! -e /config/kobo/kobo.db ] && kubectl -n kobo get deploy kobo -o jsonpath='{.spec.template.spec.volumes[0].persistentVolumeClaim.claimName}' 2>/dev/null | grep -qx kobo-data; then
    echo "copying kobo's data from the kobo-data volume to /config/kobo"
    kubectl -n kobo exec deploy/kobo -- tar -c -C /data . | tar -x -C /config/kobo
  fi
fi
# Slack. With an address Slack can reach (SLACK_URL), an agent's Slack app is made in one press
# and Slack sends its events there; the box answers Slack's two paths on that address and
# nothing else. Without one, the Slack tab takes an app the person makes at Slack, which
# connects outward and needs no address. When the room is browsed at that same address
# (ROOM_URL), the address is left open: the room has sign-in there.
slack_host() { local h=${1#https://}; h=${h%%/*}; echo "${h%%:*}"; }
case ${SLACK_URL:-} in *[!A-Za-z0-9.:/_~-]*)
  echo "SLACK_URL ($SLACK_URL) must be a plain https:// address; Slack is set up as if it were not given"; SLACK_URL= ;;
esac
case ${SLACK_URL:-} in
  https://?*)
    SLACK_URL=${SLACK_URL%/}
    MCP="${MCP:+$MCP, }issuer_base_url: \"$SLACK_URL\""
    if [ "$(slack_host "$SLACK_URL")" = "$(slack_host "${ROOM_URL:-}")" ]; then
      kubectl -n kobo delete ingressroute/slack-door middleware/slack-door-https middleware/slack-door-closed --ignore-not-found >/dev/null
    else
      sed "s/@SLACK_HOST@/$(slack_host "$SLACK_URL")/g" $KIT/overlays/kobo/slack-door.yaml | applied -f -
    fi ;;
  *)
    [ -z "${SLACK_URL:-}" ] || echo "SLACK_URL must start with https://; Slack is set up as if it were not given"
    sed -i '/^slack_relay:/d' $O/config.yaml
    kubectl -n kobo delete ingressroute/slack-door middleware/slack-door-https middleware/slack-door-closed --ignore-not-found >/dev/null ;;
esac
[ -z "$LINKS" ] || echo "sidebar_links: [$LINKS]" >> $O/config.yaml
[ -z "$MCP" ] || echo "mcp: {$MCP}" >> $O/config.yaml
# kobo reads these files only when it starts. Their hash on its pod restarts it when one changes, such
# as when Chat is turned on later: until then kobo refuses Chat's connection (phase 80).
cat >> $O/kustomization.yaml <<Y
  - target: {kind: Deployment, name: kobo}
    patch: |
      - {op: add, path: /spec/template/metadata/annotations/bento~1config, value: "$(cat $O/config.yaml $O/org.yaml $O/gh | sha256sum | cut -c1-16)"}
Y
applied -f /root/kobo/k8s/cluster/rbac.yaml
[ -s /root/.cabal/token ] || { echo "no cbl login; run phase 30 first"; exit 1; }
if [ "$(kubectl -n kobo get secret kobo-cabal -o jsonpath='{.data.CABAL_OPERATOR_TOKEN}' 2>/dev/null | base64 -d)" != "$(cat /root/.cabal/token)" ]; then
  # kobo's admin calls need an `operator` token, and since cabal issue 403
  # cabal issues those only through bootstrap or /auth/renew (stack's dogfood source
  # `cabal-token:service:kobo:operator` is refused). kobo never renews, so this stopgap
  # hands it the operator login's token. Compared on every boot, and every hour by
  # box/renew-login.sh, which is what replaces kobo's copy while the box runs.
  kubectl -n kobo create secret generic kobo-cabal --from-file=CABAL_OPERATOR_TOKEN=/root/.cabal/token \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl -n kobo rollout restart deploy/kobo >/dev/null 2>&1 || true
fi
applied -k $O
kubectl -n kobo rollout status deploy/kobo --timeout=300s
# kobo's directory storage expects the skills catalog folder; it creates only personas/ itself.
kubectl -n kobo exec deploy/kobo -- mkdir -p /data/catalogs/skills
pf kobo kobo 8082:80
for i in $(seq 1 20); do curl -sf http://127.0.0.1:8082/api/healthz >/dev/null && break; sleep 3; done
kobo_api
# The load step calls gojira-k8s on kobo's hook; it needs kobo's PVC, so it starts here.
bash $KIT/phases/75-gojira-k8s.sh
# The room's first model. The room asks for it on its first page (kobo's setup form); a model
# in the settings answers the form here, the same way a person would, once.
ROOM_MODEL=$(kc $KOBO/api/catalog/models | jq -r '.default // empty')
if [ -z "$ROOM_MODEL" ] && [ -n "$SETUP_PLACE" ]; then
  jq -n --arg place "$SETUP_PLACE" --arg address "$SETUP_ADDRESS" --arg key "$MODEL_API_KEY" --arg model "$SETUP_MODEL" \
    '{place: $place, address: $address, key: $key, models: [$model]}' > /tmp/setup.json
  kc -X POST $KOBO/api/setup -H 'Content-Type: application/json' -d @/tmp/setup.json | jq -c '{connection, offered, failed, error}'
  rm -f /tmp/setup.json
  ROOM_MODEL=$(kc $KOBO/api/catalog/models | jq -r '.default // empty')
fi
if [ -z "$ROOM_MODEL" ] && [ -n "$SETUP_PLACE" ]; then
  echo "kobo did not take the model in the settings ($SETUP_MODEL at $SETUP_ADDRESS): see its answer above. bento-check fails until it does; the next start tries again"
elif [ -z "$ROOM_MODEL" ]; then echo "kobo has no model yet: open the room and it asks where yours is"; fi
# The room's concierge persona, in every room's catalog: onigiri wears it, and anyone may give it to an agent.
r=$(kc -o /dev/null -w '%{http_code}' -X POST $KOBO/api/personas -H 'Content-Type: application/json' \
  -d @$KIT/overlays/kobo/concierge-persona.json)
case $r in 201|409) ;; *) echo "kobo refused the Concierge persona (HTTP $r)"; exit 1 ;; esac
# onigiri, the room's concierge, for a box whose settings name a model kobo takes: after that the marker keeps a deleted
# one deleted. A box whose model was given on the room's first page gets none: a later start
# would otherwise add an agent nobody asked for.
A=$SAMPLE_AGENT
make_agent() {
  # kobo hands the agent its Secret through External Secrets, which installs beside this phase
  # (phase 55). kobo's wiring step fails if External Secrets' webhook can't yet check a
  # ClusterSecretStore, so wait until it checks one: a server dry run, which creates nothing.
  accepted= probe=
  for i in $(seq 1 100); do
    probe=$(printf '%s\n' 'apiVersion: external-secrets.io/v1' 'kind: ClusterSecretStore' \
      'metadata: {name: bento-webhook-probe}' 'spec: {provider: {fake: {data: []}}}' \
      | kubectl apply --dry-run=server -f - 2>&1) && { accepted=1; break; }
    sleep 3
  done
  # Say so here, not later at onigiri's rollout, where the log would never name External Secrets.
  if [ -z "$accepted" ]; then
    echo "External Secrets' webhook did not accept a ClusterSecretStore: $(echo "$probe" | tail -3)"
    exit 1
  fi
  kc -X POST $KOBO/api/agents -H 'Content-Type: application/json' \
    -d "{\"name\":\"$A\",\"persona\":\"concierge\",\"model\":\"$ROOM_MODEL\"}"; echo
}
if [ -n "$ROOM_MODEL" ] && [ -n "$SETUP_PLACE" ] && [ ! -e /state/sample-agent ] && ! kc -f $KOBO/api/agents/$A >/dev/null; then
  make_agent
fi
# Gone, or a delete that was cut short: kobo drops the agent's folder first and its row last.
GONE=
if [ -e /state/sample-agent ]; then
  case "$(kc -w ' %{http_code}' $KOBO/api/agents/$A)" in
    *" 404") GONE="was deleted" ;;
    *) case "$(kc $KOBO/api/agents/$A | jq -r .status)" in destroying|destroy_failed) GONE="is half deleted; press Destroy again in kobo to finish" ;; esac ;;
  esac
fi
if [ -n "$GONE" ]; then
  echo "sample agent $A $GONE; leaving it that way"
elif ! kc -f $KOBO/api/agents/$A >/dev/null; then
  if [ -z "$SETUP_PLACE" ]; then :
  elif [ -z "$ROOM_MODEL" ]; then echo "no sample agent: kobo has no model"
  else echo "kobo did not make the sample agent $A: see its answer above. The next start tries again"; fi
else
  for i in $(seq 1 40); do s=$(kc $KOBO/api/agents/$A | jq -r .status); [ "$s" = ready ] || [ "$s" = failed ] && break; sleep 3; done
  kc $KOBO/api/agents/$A | jq -c '{status, steps: [.steps[] | "\(.name)=\(.status)"]}'
  # A sample agent kobo could not finish, and that never ran, would leave every later start
  # waiting on a Deployment that cannot come up: make it again. One that has run is left alone.
  # Only bento's own: the settings named the model (SETUP_PLACE), as when bento made it above.
  if [ "$s" = failed ] && [ ! -e /state/sample-agent ] && [ -n "$ROOM_MODEL" ] && [ -n "$SETUP_PLACE" ] \
     && [ "$(kubectl -n $A get deploy $A -o jsonpath='{.status.availableReplicas}' 2>/dev/null)" = "" ]; then
    echo "kobo could not finish the sample agent $A ($(kc $KOBO/api/agents/$A | jq -r '[.steps[] | select(.status == "failed") | .name] | join(", ")')); making it again"
    kc -o /dev/null -X DELETE $KOBO/api/agents/$A
    for i in $(seq 1 60); do c=$(kc -o /dev/null -w '%{http_code}' $KOBO/api/agents/$A); [ "$c" = 404 ] && break; sleep 3; done
    if [ "$c" != 404 ]; then
      echo "kobo did not finish deleting $A (status $(kc $KOBO/api/agents/$A | jq -r .status)); press Destroy in kobo, then restart the box"
      exit 1
    fi
    make_agent
    for i in $(seq 1 40); do s=$(kc $KOBO/api/agents/$A | jq -r .status); [ "$s" = ready ] || [ "$s" = failed ] && break; sleep 3; done
    kc $KOBO/api/agents/$A | jq -c '{status, steps: [.steps[] | "\(.name)=\(.status)"]}'
  fi
  # The box reports healthy when this Job ends: wait for the agent itself, not only kobo's record.
  # On an upgrade gojira-k8s is still moving the agent into its own namespace, memory first, and
  # its Deployment is not there yet: rollout status would fail at once on one that does not exist.
  for i in $(seq 1 100); do kubectl -n $A get deploy $A >/dev/null 2>&1 && break; sleep 3; done
  kubectl -n $A rollout status deploy/$A --timeout=300s
  touch /state/sample-agent
  # Once per box: an onigiri from before the concierge changes persona, then onigiri reads the roster
  # without calling other agents (roster-only). The marker leaves later changes made in kobo alone.
  if [ ! -e /state/concierge ] && [ "$(kc $KOBO/api/agents/$A | jq -r .status)" = ready ]; then
    put() { kc -o /dev/null -w '%{http_code}' -X PUT "$KOBO/api/agents/$A/$1" -H 'Content-Type: application/json' -d "$2"; }
    cur=$(kc $KOBO/api/agents/$A | jq -r '"\(.persona) \(.colleague_mode)"')
    case "${cur% *}" in
      helpful-generalist|concierge)
        rp=200; [ "${cur% *}" = concierge ] || rp=$(put persona '{"persona":"concierge"}')
        # With guardrails on, an agent's rules live in its guardrails.md, and the persona PUT keeps
        # only the persona's text. So the rules onigiri was born with as helpful-generalist are
        # swapped for the Concierge's here; rules anyone added stay, in their order.
        rg="not sent"
        if [ "$rp" = 200 ]; then
          g=$(kc $KOBO/api/agents/$A/guardrails)
          # An error body has no rules either: only a list kobo actually read may count as "nothing to swap".
          if [ -z "$(echo "$g" | jq -r '.sha // empty' 2>/dev/null)" ]; then rg="unread"
          elif [ "$(echo "$g" | jq '[.rules[]? | select(.source.kind == "persona" and .source.ref == "helpful-generalist")] | length')" = 0 ]; then rg=200
          else
            body=$(jq -n --argjson g "$g" --slurpfile p $KIT/overlays/kobo/concierge-persona.json '{base_sha: $g.sha, rules:
              ([$g.rules[] | select((.source.kind == "persona" and .source.ref == "helpful-generalist") | not)
                | {text: .line, id, source_kind: .source.kind, source_ref: .source.ref}]
               + [$p[0].rules[] | {text: ., source_kind: "persona", source_ref: "concierge"}])}')
            rg=$(put guardrails "$body")
          fi
        fi
        # A mode PUT for an unchanged mode still clones the room's repository: send it only when needed.
        rm="not sent"; [ "$rg" != 200 ] || { rm=200; [ "${cur#* }" = roster-only ] || rm=$(put colleague-mode '{"mode":"roster-only"}'); }
        echo "onigiri as concierge: persona HTTP $rp, rules HTTP $rg, colleague mode HTTP $rm"
        if [ "$rp$rg$rm" = 200200200 ]; then
          touch /state/concierge
          # gojira-k8s's /reload restarts onigiri before kobo answers a PUT: the box is healthy only
          # once that new pod is up, not the one waited for above.
          [ "$cur" = "concierge roster-only" ] || kubectl -n $A rollout status deploy/$A --timeout=300s
        else
          echo "kobo did not finish making onigiri the concierge; the next start tries again"
        fi ;;
      *) echo "onigiri wears persona ${cur% *}, which bento did not give it; leaving it as it is"
         touch /state/concierge ;;
    esac
  fi
fi
# Agents made before bento tagged the runtime with its version (issue 8) still name
# daedalus-runtime:bento. kobo reads the runtime's version from that tag, finds none, and keeps
# long-task trimming, memory in conversation and ask.person off for them. :bento and
# :$DAEDALUS_TAG are the same build, so move each one that follows the room onto the room's tag:
# kobo's own "update every agent" skips folder agents, which every bento agent is. One that
# isn't ready is tried again at the next start; one that holds a runtime of its own is left on it.
# Nothing here may end the phase: a call kobo doesn't answer (curl fails) skips that agent.
OLD=docker.io/library/daedalus-runtime:bento
for n in $(kc $KOBO/api/agents | jq -r '.agents[]? | select(.status == "ready") | .name'); do
  a=$(kc $KOBO/api/agents/$n) || { echo "kobo did not answer about $n; the next start tries again"; continue; }
  [ "$(echo "$a" | jq -r '.built_runtime_image // empty')" = $OLD ] || continue
  [ "$(echo "$a" | jq -r .runtime_pinned)" = false ] || { echo "$n holds $OLD by choice; leaving it"; continue; }
  room=$(echo "$a" | jq -r '.room_runtime_image // empty')
  case $room in *:v[0-9]*) ;; *) echo "kobo's room runtime is '$room', not a version tag; not moving $n"; continue ;; esac
  : > /tmp/runtime-move
  r=$(kc -o /tmp/runtime-move -w '%{http_code}' -X PATCH $KOBO/api/agents/$n/runtime \
    -H 'Content-Type: application/json' -d "$(jq -nc --arg r "$room" '{runtime_image: $r}')") || r=000
  if [ "$r" = 200 ]; then
    echo "$n moved from $OLD to $room"
    # gojira-k8s restarts the agent with the new commit: wait for it, as for the concierge above.
    # On an upgrade it may still be moving the agent into its own namespace.
    for i in $(seq 1 100); do kubectl -n $n get deploy $n >/dev/null 2>&1 && break; sleep 3; done
    kubectl -n $n rollout status deploy/$n --timeout=300s || echo "$n did not come back after its runtime move"
  else
    echo "kobo did not move $n to $room (HTTP $r: $(head -c 300 /tmp/runtime-move)); the next start tries again"
  fi
done
