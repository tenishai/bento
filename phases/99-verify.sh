. /root/kit/env.sh; set -u
export CABAL_URL=http://127.0.0.1:7400
ok() { printf "%-34s %s\n" "$1" "$2"; }
# The reply in `cbl chat archivist`'s output, on one line: a model may start with a blank line. The
# chat's own next prompt and "bye." aren't part of it.
reply() { sed -n '/^> archivist:/,$p' | sed -e '1s/^> archivist: *//' -e 's/^> *$//' -e 's/^bye\.$//' | tr '\n' ' ' | sed -e 's/^ *//' -e 's/ *$//'; }
pf cabal cabal-core 7400:7400; pf sero sero 8000:8000; pf bab bab 8081:8080; pf kobo kobo 8082:80; kobo_api
# cabal's own personas call the model named in the settings, not the room's: with none this check is skipped.
if [ -z "$MODEL_ID" ]; then
ok "cabal: archivist chat" "SKIP cabal's own personas have no model (MODEL_ID is not set); agents use the room's"
else
r=$(timeout 300 cbl chat archivist <<<'In one sentence, what are you?' 2>/tmp/chat-err | reply)
e=$(grep -m1 -iE 'error|could not reach|no token' /tmp/chat-err || true)
ok "cabal: archivist chat" "$([ -n "$r" ] && [ -z "$e" ] && echo PASS || echo FAIL) ${e:-${r:0:90}}"   # an empty reply is a failed model call
fi
H="x-forwarded-email: $HOME_EMAIL"
r=$(curl -s -H "$H" http://127.0.0.1:8000/api/namespaces)
ok "sero: namespaces API" "$(echo "$r" | grep -q home && echo PASS || echo FAIL) ${r:0:90}"
V="hello at $(date -u +%H:%M:%S)"
# POST only creates; an existing path is a PATCH.
r=$(curl -s -X PATCH -H "$H" -H 'Content-Type: application/json' http://127.0.0.1:8000/api/namespaces/home/secrets/apps/demo/creds -d "{\"env\":\"dev\",\"values\":{\"greeting\":\"$V\"},\"apply\":true}" | jq -r .applied)
ok "sero: secret write" "$([ "$r" = true ] && echo PASS || echo FAIL) applied=$r"
kubectl -n demo annotate externalsecret demo-creds force-sync=$(date +%s) --overwrite >/dev/null
for i in $(seq 1 20); do r=$(kubectl -n demo get secret demo-creds -o jsonpath='{.data.greeting}' 2>/dev/null | base64 -d); [ "$r" = "$V" ] && break; sleep 3; done
ok "sero: update reaches the Secret" "$([ "$r" = "$V" ] && echo PASS || echo FAIL) $r"
CT=$(kubectl -n bab get secret bab-secrets -o jsonpath='{.data.BAB_CONSOLE_TOKEN}' | base64 -d)
r=$(curl -s -H "X-Bab-Console-Token: $CT" -H "X-Bab-Actor: $HOME_EMAIL" -H 'Content-Type: application/json' http://127.0.0.1:8081/check -d '{"agent":"librarian","action":"github_repos_read","object":"integration:github"}'); unset CT
ok "bab: ungranted read denied" "$(echo "$r" | jq -e '.verdict=="deny" and .degraded==false' >/dev/null && echo PASS || echo FAIL) $(echo "$r" | jq -r .reason | head -c 80)"
A=$SAMPLE_AGENT
# The Create dialog needs a wired room; failing checks name what the UI will block on.
r=$(kc $KOBO/api/org/status | jq -r '[.wired, ([.checks[] | select(.ok|not) | .id] - ["skills-index"] | join(","))] | join(" ")')
ok "kobo: room wired (Create dialog)" "$([ "$r" = "true " ] && echo PASS || echo FAIL) wired/failing=$r"
ROOM_MODEL=$(kc $KOBO/api/catalog/models | jq -r '.default // empty')
# Settings that name a model expect kobo to take it and make the sample agent: either one missing fails.
NEVER_MADE=
if [ -n "$SETUP_PLACE" ] && [ -z "$ROOM_MODEL" ]; then
  ok "kobo: the settings' model" "FAIL kobo did not take $SETUP_MODEL; phase 70 in the install log has its answer"
fi
if [ ! -e /state/sample-agent ] && [ "$(kc -o /dev/null -w '%{http_code}' $KOBO/api/agents/$A)" = 404 ]; then
  if [ -n "$SETUP_PLACE" ]; then NEVER_MADE=1
  # A room that started with no model has no sample agent: check the first agent its person made,
  # whatever its state, so a failed one is reported as failed.
  else A=$(kc $KOBO/api/agents | jq -r '[.agents[].name][0] // empty'); fi
fi
if [ -n "$NEVER_MADE" ]; then ok "kobo: sample agent $A" "FAIL it was never made; phase 70 in the install log says why"
elif [ -z "$A" ] && [ -z "$ROOM_MODEL" ]; then ok "kobo: an agent" "SKIP the room has no model yet; open it and it asks for one"
elif [ -z "$A" ]; then ok "kobo: an agent" "SKIP no agent yet; make one in the room"
elif [ -e /state/sample-agent ] && [ "$(kc -o /dev/null -w '%{http_code}' $KOBO/api/agents/$A)" = 404 ]; then ok "kobo: sample agent $A" "SKIP it was deleted"; else
r=$(kc $KOBO/api/agents/$A | jq -r .status)
ok "kobo: $A composed" "$([ "$r" = ready ] && echo PASS || echo FAIL) status=$r"
if [ "$A" = "$SAMPLE_AGENT" ]; then
  r=$(kc $KOBO/api/agents/$A | jq -r '"\(.persona) \(.colleague_mode)"')
  # Once phase 70 has made it the concierge (the marker), a different persona or mode was chosen in kobo.
  if [ "$r" = "concierge roster-only" ]; then ok "kobo: $A is the concierge" "PASS persona/mode=$r"
  elif [ -e /state/concierge ]; then ok "kobo: $A is the concierge" "SKIP changed in kobo: persona/mode=$r"
  else ok "kobo: $A is the concierge" "FAIL the switch has not finished (phase 70 retries at the next start): persona/mode=$r"; fi
fi
d=$(kubectl -n $A get deploy $A -o jsonpath='{.metadata.labels.gojira\.dev/class}' 2>/dev/null)
ok "gojira-k8s: deployed by kobo's hook" "$([ "$d" = agent ] && echo PASS || echo FAIL) class=$d"
r=$(timeout 700 cbl dispatch $A 'In one sentence, who are you?' 2>&1 | tr '\n' ' ')
ok "cabal -> $A (JWT, federated)" "$(echo "$r" | grep -q '^\[completed\]' && echo PASS || echo FAIL) ${r:0:80}"
fi
# RuntimeClass gvisor: a pod that asks for it must run on gVisor's kernel, not the host's.
# It runs this check's own image, which is baked in, so the box needs no network for it.
IMG=$(kubectl -n bento get pod "$HOSTNAME" -o jsonpath='{.spec.containers[0].image}')
P=gvisor-check-$(date +%s)   # a fresh name: a pod an interrupted check left behind can't block this one
r=$(timeout 180 kubectl -n bento run "$P" --rm -i --restart=Never --quiet --image="$IMG" --image-pull-policy=Never \
  --overrides='{"spec":{"runtimeClassName":"gvisor","automountServiceAccountToken":false}}' --command -- uname -r 2>&1 | tail -1)
kubectl -n bento delete pod "$P" --ignore-not-found --wait=false >/dev/null 2>&1   # if the timeout cut --rm short
ok "gvisor: runtime class" "$(echo "$r" | grep -q -- '-gvisor$' && echo PASS || echo FAIL) kernel=${r:0:60}"
# Network rules: what keeps ergon's workers from going out except through its proxy. k3s enforces them
# with the host's kernel, so on a host where that doesn't work nothing else looks wrong. One pod reaches
# the cluster's DNS server by its Service (routed, as traffic out of the box is) and by its pod address (the
# same bridge); under a rule that allows nothing out it must reach neither. No outside address is
# needed, so it works offline.
kubectl -n bento delete pod,networkpolicy -l bento/check=network --ignore-not-found --wait=false >/dev/null 2>&1   # left by an interrupted check
P=network-check-$(date +%s)
DNS="$(kubectl -n kube-system get svc kube-dns -o jsonpath='{.spec.clusterIP}') $(kubectl -n kube-system get pods -l k8s-app=kube-dns --field-selector=status.phase=Running -o jsonpath='{.items[0].status.podIP}')"
kubectl -n bento run "$P" --restart=Never --quiet --image="$IMG" --image-pull-policy=Never --labels="bento/check=network,bento/check-name=$P" \
  --overrides='{"spec":{"automountServiceAccountToken":false,"terminationGracePeriodSeconds":0}}' --command -- sleep 300 >/dev/null 2>&1
kubectl -n bento wait --for=condition=Ready "pod/$P" --timeout=90s >/dev/null 2>&1
# The addresses the pod can open a connection to; "?" when the pod itself couldn't be asked.
reached() {
  local x; x=$(kubectl -n bento exec "$P" -- bash -c 'for a in "$@"; do timeout 3 bash -c "exec 3<>/dev/tcp/$a/53" 2>/dev/null && echo "$a"; done; echo asked' _ $DNS 2>/dev/null | tr '\n' ' ')
  case $x in *"asked ") x=${x%asked }; echo "${x% }" ;; *) echo "?" ;; esac
}
r=$(reached)
if [ "$r" != "$DNS" ]; then ok "network rules are enforced" "FAIL can't tell: with no rule the test pod reached '$r', not '$DNS'"
else
  kubectl apply -f - >/dev/null <<Y
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: $P, namespace: bento, labels: {bento/check: network}}
spec: {podSelector: {matchLabels: {bento/check-name: $P}}, policyTypes: [Egress], egress: []}
Y
  for i in $(seq 1 10); do r=$(reached); [ -z "$r" ] && break; sleep 2; done   # k3s puts a rule in within seconds
  ok "network rules are enforced" "$([ -z "$r" ] && echo PASS || echo "FAIL a pod that may reach nothing still reaches: $r (? means it couldn't be asked). ergon's limits on what its workers reach don't hold on this machine")"
fi
kubectl -n bento delete pod,networkpolicy -l bento/check=network --ignore-not-found --wait=false >/dev/null 2>&1
if kubectl -n open-webui get deploy chat >/dev/null 2>&1; then
r=$(kubectl -n open-webui exec deploy/chat -c open-webui -- python -c '
import json, os, sqlite3, urllib.request as u
door = json.load(u.urlopen("http://127.0.0.1:9099/v1/models", timeout=20))["data"]
row = sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True).execute("select value from config where key = ?", ("tool_server.connections",)).fetchone()
kobo = [c["auth_type"] for c in json.loads(row[0] if row else "[]") if (c.get("info") or {}).get("id") == "kobo"]
assert door[0]["id"] == "onigiri", door
print("up models=%d kobo=%s" % (len(door) - 1, (kobo or ["removed"])[0]))' 2>&1 | tail -1)
ok "chat: models and kobo's tools" "$(echo "$r" | grep -q '^up' && echo PASS || echo FAIL) ${r:0:90}"
else ok "chat" "SKIP it is off (CHAT_URL)"; fi
if kubectl -n ergon-setup get deploy ergon-setup >/dev/null 2>&1; then
pf ergon-setup ergon-setup 8090:8090
r=$(curl -s -m 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/work/setup/healthz)
ok "ergon: setup page" "$([ "$r" = 200 ] && echo PASS || echo FAIL) healthz=$r"
r=$(kubectl -n ergon-setup get deploy box-model -o jsonpath='{.status.availableReplicas}' 2>&1)
ok "ergon: the developers' model" "$([ "$r" = 1 ] && echo PASS || echo FAIL) ready=${r:0:60}"
else ok "ergon: setup page" "SKIP it is off (ERGON_SETUP, or no Chat)"; fi
kubectl top nodes --no-headers | awk '{print "node memory: " $4 " (" $5 ")"}'
kubectl get pods -A --no-headers | awk '$4!="Running" && $4!="Completed" {print "not running:", $1"/"$2, $4}'
