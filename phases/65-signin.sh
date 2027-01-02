# kobo's own sign-in, on when the box is given ROOM_URL: its https address as a browser
# reaches it (https://192.168.1.20:8443, say). kobo refuses plain-http sign-in anywhere but
# localhost, so the box makes its own certificate authority and serves https with it. Without
# ROOM_URL the room stays open with no sign-in, as before.
. /root/kit/env.sh; set -eu
if [ -z "${ROOM_URL:-}" ]; then
  # A box that had sign-in: kobo_api (env.sh) goes by the stored address, so drop it, the stored
  # account and Dex. The client secret and session key stay for the next time it is turned on.
  if kubectl -n kobo get secret kobo-sign-in >/dev/null 2>&1; then
    kubectl -n kobo patch secret kobo-sign-in --type=merge \
      -p '{"data":{"ROOM_URL":null,"ADMIN_EMAIL":null,"ADMIN_PASSWORD":null}}' >/dev/null
    kubectl -n kobo delete deploy/dex svc/dex ingress/dex secret/dex-config configmap/dex-web --ignore-not-found >/dev/null
    echo "kobo sign-in turned off"
  fi
  echo "ROOM_URL unset: kobo runs with no sign-in"; exit 0
fi
# A bad one stops here: going on without it would leave the room open.
ROOM_URL=${ROOM_URL%/}
case $ROOM_URL in https://*[!A-Za-z0-9.:-]*) false ;; https://*) ;; *) false ;; esac || {
  echo "ROOM_URL ($ROOM_URL) must be https:// and an address, with a port if it has one and nothing after that"; exit 1; }
[ -n "$ADMIN_PASSWORD" ] || { echo "ROOM_URL needs ADMIN_PASSWORD"; exit 1; }
H=$(echo "$ROOM_URL" | sed -E 's#^https://([^/:]+).*#\1#')
S=/state/tls; mkdir -p $S
# 1. The CA is made once and kept; the serving certificate is re-made when the address changes.
[ -s $S/ca.key ] || openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
  -subj "/CN=bento CA" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -keyout $S/ca.key -out $S/ca.crt 2>/dev/null
if [ "$(cat $S/host 2>/dev/null)" != "$H" ] || [ ! -s $S/tls.crt ]; then
  case "$H" in *[!0-9.]*) SAN="DNS:$H";; *) SAN="IP:$H";; esac
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$H" -keyout $S/tls.key -out $S/tls.csr 2>/dev/null
  printf "subjectAltName=%s,DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n" "$SAN" > $S/ext
  # 825 days: the longest a browser accepts for a server certificate.
  openssl x509 -req -in $S/tls.csr -CA $S/ca.crt -CAkey $S/ca.key -CAcreateserial -days 825 -extfile $S/ext -out $S/tls.crt 2>/dev/null
  echo "$H" > $S/host
fi
kubectl -n default create secret tls bento-tls --cert=$S/tls.crt --key=$S/tls.key --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl apply -f - >/dev/null <<Y
apiVersion: traefik.io/v1alpha1
kind: TLSStore
metadata: {name: default, namespace: default}
spec: {defaultCertificate: {secretName: bento-tls}}
Y
# kobo checks the login service over https, so it gets the usual CA bundle plus the box's CA.
kubectl create ns kobo --dry-run=client -o yaml | kubectl apply -f - >/dev/null
cat "$(python -c 'import certifi; print(certifi.where())')" $S/ca.crt > $S/bundle.pem
kubectl -n kobo create configmap bento-ca --from-file=ca.crt=$S/ca.crt --from-file=bundle.pem=$S/bundle.pem \
  --dry-run=client -o yaml | kubectl apply -f - >/dev/null
# 2. Made once: kobo's client secret at Dex and kobo's session key. The account and its
# password follow ADMIN_EMAIL and ADMIN_PASSWORD on every boot.
if ! kubectl -n kobo get secret kobo-sign-in >/dev/null 2>&1; then
  kubectl -n kobo create secret generic kobo-sign-in \
    --from-literal=KOBO_SIGN_IN_CLIENT_SECRET="$(rand)" \
    --from-literal=KOBO_SESSION_KEY="$(head -c 32 /dev/urandom | base64)" >/dev/null
fi
python -c 'import json, sys; print(json.dumps({"stringData": dict(zip(["ROOM_URL", "ADMIN_EMAIL", "ADMIN_PASSWORD"], sys.argv[1:]))}))' \
  "$ROOM_URL" "$ADMIN_EMAIL" "$ADMIN_PASSWORD" > /tmp/sign-in.json
kubectl -n kobo patch secret kobo-sign-in --type=merge --patch-file /tmp/sign-in.json >/dev/null; rm -f /tmp/sign-in.json
g() { kubectl -n kobo get secret kobo-sign-in -o jsonpath="{.data.$1}" | base64 -d; }
HASH=$(python -W ignore -c 'import crypt, sys; print(crypt.crypt(sys.argv[1], crypt.mksalt(crypt.METHOD_BLOWFISH, rounds=1024)))' "$(g ADMIN_PASSWORD)")
# 3. Dex, rendered for this address. Its store is memory: a restart signs Dex itself out, and Claude Code
# has to log in to ergon again; kobo's own sessions (7 days) are unaffected.
cat > /tmp/dex.yaml <<Y
issuer: $ROOM_URL/dex
storage: {type: memory}
web: {http: 0.0.0.0:5556}
oauth2: {skipApprovalScreen: true}
frontend: {dir: /srv/dex/web, theme: kobo, issuer: kobo}
enablePasswordDB: true
staticPasswords:
  - {email: "$(g ADMIN_EMAIL)", hash: "$HASH", username: admin, userID: 0d1e5c6a-7b2f-4e8a-9c3d-5f6a7b8c9d01}
staticClients:
  - {id: kobo, name: kobo, secret: "$(g KOBO_SIGN_IN_CLIENT_SECRET)", redirectURIs: ["$ROOM_URL/auth/callback"], postLogoutRedirectURIs: ["$ROOM_URL/auth/signed-out"]}
Y
# With Chat, one sign-in opens both: Dex keeps a session, and tells Chat when kobo ends it.
SESSIONS=false
if chat_on; then
  SESSIONS=true; chat_keys
  ck() { kubectl -n open-webui get secret chat-keys -o jsonpath="{.data.$1}" | base64 -d; }
  cat >> /tmp/dex.yaml <<Y
  - {id: open-webui, name: Chat, secret: "$(ck OAUTH_CLIENT_SECRET)", redirectURIs: ["$CHAT_URL/oauth/oidc/callback", "$CHAT_URL/oauth/oidc/login/callback"], postLogoutRedirectURIs: ["$CHAT_URL/"], backchannelLogoutURI: "$CHAT_URL/oauth/backchannel-logout"}
sessions: {absoluteLifetime: 168h, validIfNotUsedFor: 168h, ssoSharedWithDefault: all, cookieEncryptionKey: "$(ck DEX_COOKIE_KEY)"}
Y
fi
# ergon's Work page and its setup helper share one client. Dex's redirect list is exact.
if setup_on || ergon_in; then
  ergon_keys
  OS=$(kubectl -n ergon-setup get secret ergon-setup-oidc -o jsonpath='{.data.client-secret}' | base64 -d)
  sed -i "/^staticClients:/a\\  - {id: ergon, name: Work, secret: \"$OS\", redirectURIs: [\"$ROOM_URL/work/auth/callback\", \"$ROOM_URL/work/setup/auth/callback\"]}" /tmp/dex.yaml
  # Claude Code's own login to ergon: a public client, so no secret anywhere. It has no redirectURIs because
  # Dex takes any http://localhost port for a public client, and Claude Code picks its port at each login.
  # Dex also accepts the other loopback addresses and its own out-of-band address, and refuses any other site.
  sed -i "/^staticClients:/a\\  - {id: claude-code, name: Claude Code, public: true}" /tmp/dex.yaml
fi
kubectl -n kobo create secret generic dex-config --from-file=config.yaml=/tmp/dex.yaml --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f /tmp/dex.yaml
kubectl -n kobo create configmap dex-web --from-file=$KIT/overlays/dex/web --dry-run=client -o yaml | kubectl apply -f - >/dev/null
sed "s/@SESSIONS@/$SESSIONS/" $KIT/overlays/dex/dex.yaml | applied -f -
kubectl -n kobo rollout restart deploy/dex >/dev/null
kubectl -n kobo rollout status deploy/dex --timeout=180s
if [ -n "${CONFIG:-}" ]; then cp $S/ca.crt /config/ca.crt && chown "$PUID:$PGID" /config/ca.crt; fi
echo "kobo sign-in: $ROOM_URL as $(g ADMIN_EMAIL)"
