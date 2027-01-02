#!/bin/sh
# Render the boot manifests from the environment, then run k3s as the cluster's one node.
set -eu
# The model is optional here: with none, the room asks for it on its first page.
: "${MODEL_ID:=}" "${MODEL_BASE:=}" "${MODEL_API_KEY:=}"
[ -z "$MODEL_ID" ] || [ -n "$MODEL_BASE$MODEL_API_KEY" ] || { echo "MODEL_ID is set: also set MODEL_BASE (a self-hosted OpenAI-style server) or MODEL_API_KEY (a hosted model)" >&2; exit 1; }
# ROOM_URL opens the box to other machines, and its one account is an admin, so it needs a password
# of its own. k0b0 was the default up to 0.1.0, and anyone can look it up.
if [ -n "${ROOM_URL:-}" ]; then
  case "${ADMIN_PASSWORD:-}" in ''|k0b0)
    echo "ROOM_URL is set, so other machines can reach this box: give its admin account a password of your own. Set ADMIN_PASSWORD (in .env with Docker Compose, or -e ADMIN_PASSWORD='choose-your-own' with docker run), then start the box again. It can't be k0b0, the old default. Nothing was changed." >&2
    exit 1 ;;
  esac
fi
# k3s will not start without a default route (its air-gap docs say add a dummy one). A
# network with no way out, such as a Docker --internal network, has none.
ip route | grep -q "^default" || ip route add default dev eth0
M=/var/lib/rancher/k3s/server/manifests
mkdir -p "$M"
rm -f "$M"/bento-*.yaml
# The machine the box runs on, by name, inside the cluster: pods do not see Docker's own
# name for it. The address is the one in Docker's DNS, else the one --add-host or compose wrote
# in /etc/hosts (nslookup doesn't read it), else the way out of the box.
HOSTIP=$(nslookup host.docker.internal 2>/dev/null | awk '/^Address/ && !/:53$/ && $NF !~ /:/ {a=$NF} END {print a}')
[ -n "$HOSTIP" ] || HOSTIP=$(awk '$1 !~ /:/ && /[ \t]host\.docker\.internal([ \t]|$)/ {print $1; exit}' /etc/hosts)
[ -n "$HOSTIP" ] || HOSTIP=$(ip route | awk '/^default/ {print $3; exit}')
cat > "$M/bento-host.yaml" <<Y
apiVersion: v1
kind: ConfigMap
metadata: {name: coredns-custom, namespace: kube-system}
data:
  host.server: |
    host.docker.internal:53 {
        hosts {
            $HOSTIP host.docker.internal
        }
    }
Y
BOOT=$(date +%s); echo "$BOOT" > /run/bento-boot
# Every image the suite runs is baked in; k3s imports what it finds in agent/images.
mkdir -p /var/lib/rancher/k3s/agent/images
for t in /opt/bento/images/*.tar; do if [ -e "$t" ]; then ln -sf "$t" /var/lib/rancher/k3s/agent/images/; fi; done
# .cache.json says which tarballs k3s has already imported, and k3s trusts it. Without containerd's
# folder (a backup that leaves it out) the images are gone, so drop the record and k3s unpacks them again.
AGENT=/var/lib/rancher/k3s/agent
if [ -z "$(ls -A $AGENT/containerd 2>/dev/null)" ] && [ -e $AGENT/images/.cache.json ]; then
  rm -f $AGENT/images/.cache.json; echo "images: containerd's folder is missing: k3s unpacks the images again"
fi
# An empty .cache.json makes k3s record each tarball's size and modification time (it follows the
# links) and skip a tarball that has not changed at the next start; a new image has new tarballs.
[ -e /var/lib/rancher/k3s/agent/images/.cache.json ] || : > /var/lib/rancher/k3s/agent/images/.cache.json
# /config (optional host folder, -v <dir>:/config): kobo's data, the CA cert and install logs,
# owned by PUID:PGID (default 1000:1000) as linuxserver.io containers do. Without it the Job
# mounts an empty stand-in and CONFIG stays empty.
: "${PUID:=1000}" "${PGID:=1000}"
if [ -d /config ]; then
  CONFIG=1; CONFIG_DIR=/config; mkdir -p /config/kobo /config/logs
  chown "$PUID:$PGID" /config /config/kobo /config/logs
else
  CONFIG=; CONFIG_DIR=/run/bento-no-config; mkdir -p $CONFIG_DIR
fi
# The installer by digest, so a box restarted on a new image waits for k3s to import it
# instead of running the old one still tagged :dev (the seed has no .ref and uses the tag).
INSTALLER=$(cat /opt/bento/images/installer.ref 2>/dev/null || echo docker.io/library/bento-installer:dev)
# ROOM_URL (optional): the box's https address as a browser reaches it; it turns on kobo's sign-in.
# CHAT_URL (optional): Chat's address as a browser reaches it; it turns Chat on (phase 80).
# WORK_URL (optional): where kobo's Work link goes instead of the box's own /work (phase 70).
# ERGON_SETUP=off leaves out the page that sets up ergon (phase 85); it is on with Chat.
# SLACK_URL (optional): the https address Slack reaches the box at (phase 70).
: "${ROOM_URL:=}" "${ADMIN_EMAIL:=}" "${ADMIN_PASSWORD:=}" "${SLACK_URL:=}" "${CHAT_URL:=}" "${WORK_URL:=}" "${ERGON_SETUP:=}" "${BENTO_LISTEN:=}"
# What a person typed goes into a single-quoted YAML string through sed: double any ' and escape
# sed's # & \. An address or a name is also kept on one line. The phases say what is wrong with one.
yq1() { printf '%s' "$1" | sed -e "s/'/''/g" -e 's/[#&\\]/\\&/g'; }
one() { yq1 "$(printf '%s' "$1" | tr '[:cntrl:]' ' ')"; }
PW=$(yq1 "$ADMIN_PASSWORD") ROOM=$(one "$ROOM_URL") SLACK=$(one "$SLACK_URL") CHAT=$(one "$CHAT_URL") WORK=$(one "$WORK_URL") SETUP=$(one "$ERGON_SETUP") LISTEN=$(one "$BENTO_LISTEN")
EMAIL=$(one "$ADMIN_EMAIL") BASE=$(one "$MODEL_BASE") MODEL=$(one "$MODEL_ID") OWNER=$(one "$PUID") GROUP=$(one "$PGID")
for f in /opt/bento/manifests/*.yaml; do
  sed -e "s#@ROOM_URL@#$ROOM#g" -e "s#@SLACK_URL@#$SLACK#g" -e "s#@CHAT_URL@#$CHAT#g" -e "s#@WORK_URL@#$WORK#g" -e "s#@ERGON_SETUP@#$SETUP#g" -e "s#@BENTO_LISTEN@#$LISTEN#g" -e "s#@ADMIN_EMAIL@#$EMAIL#g" -e "s#@ADMIN_PASSWORD@#$PW#g" -e "s#@MODEL_BASE@#$BASE#g" -e "s#@MODEL_ID@#$MODEL#g" -e "s#@BOOT@#$BOOT#g" -e "s#@INSTALLER@#$INSTALLER#g" -e "s#@CONFIG@#$CONFIG#g" -e "s#@CONFIG_DIR@#$CONFIG_DIR#g" -e "s#@PUID@#$OWNER#g" -e "s#@PGID@#$GROUP#g" "$f" > "$M/$(basename "$f")"
done
# The model key, as a Secret the boot Job reads (env.sh); never in a ConfigMap or plain env.
# k3s keeps its manifests and its Secrets in the same volume, so this file adds no exposure.
# YAML single quotes: double any '; a key has no newline.
KEY=$(printf '%s' "$MODEL_API_KEY" | tr -d '\r\n' | sed "s/'/''/g")
chmod 600 "$M/bento-bootstrap.yaml"
printf -- "---\napiVersion: v1\nkind: Secret\nmetadata: {name: model-key, namespace: bento}\nstringData: {key: '%s'}\n" "$KEY" >> "$M/bento-bootstrap.yaml"
unset KEY
# gVisor (runsc, baked in by the Dockerfile) as a containerd runtime for RuntimeClass gvisor
# (bento-gvisor.yaml). k3s does not find runsc by itself; it reads this template at each start.
# Quote the plugin name: unquoted, its dots split it into nested tables, the file still parses,
# and runsc silently goes missing (only bento-check would notice).
mkdir -p /var/lib/rancher/k3s/agent/etc/containerd
cat > /var/lib/rancher/k3s/agent/etc/containerd/config-v3.toml.tmpl <<'T'
{{ template "base" . }}

[plugins."io.containerd.cri.v1.runtime".containerd.runtimes.runsc]
  runtime_type = "io.containerd.runsc.v1"
T
# A fixed node name: k3s defaults to the hostname, which changes when the container is
# recreated, stranding every volume on the old node. The name is recorded in the volume;
# NODE_NAME overrides it.
K=/var/lib/rancher/k3s
if [ -z "${NODE_NAME:-}" ]; then
  if [ -s $K/bento-node-name ]; then NODE_NAME=$(cat $K/bento-node-name)
  else NODE_NAME=bento; fi
fi
echo "$NODE_NAME" > $K/bento-node-name
# A copy of every volume before a new image first starts on this data. Each volume lives in
# $K/storage (local-path, reclaim Delete), so an upgrade that deletes one by mistake takes the
# data with it. k3s isn't running yet, so the files are at rest. The last two copies are kept
# in $K/bento-volume-copies; BENTO_SKIP_VOLUME_COPY=1 starts without one.
V=$(stat -L -c '%n %s %Y' /opt/bento/images/* 2>/dev/null | sha256sum | cut -c1-12)
OLD=$(cat $K/bento-image-version 2>/dev/null || echo unknown)
if [ "$V" != "$OLD" ]; then
  if [ -d $K/storage ] && [ -n "$(ls -A $K/storage)" ] && [ "${BENTO_SKIP_VOLUME_COPY:-}" != 1 ]; then
    C=$K/bento-volume-copies; D=$C/$(date -u +%Y%m%dT%H%M%SZ)-$OLD
    NEED=$(du -sk $K/storage | cut -f1); FREE=$(df -Pk $K | awk 'NR==2 {print $4}')
    if [ "$FREE" -lt $((NEED + 1048576)) ]; then
      echo "a new image: copying the volumes first needs $((NEED / 1024)) MB plus 1 GB free in the data volume, and $((FREE / 1024)) MB is free. Free space (older copies in bento-volume-copies count), or set BENTO_SKIP_VOLUME_COPY=1 for this one start." >&2
      exit 1
    fi
    # A copy cut short by a crash is left as *.partial and removed here. Each step is its own
    # statement so set -e stops on a failed one; nothing is pruned or recorded until the copy is whole.
    mkdir -p $C
    rm -rf $C/*.partial
    if ! cp -a $K/storage "$D.partial"; then
      rm -rf "$D.partial"
      echo "a new image: copying the volumes to $D failed; nothing was changed. Free space, or set BENTO_SKIP_VOLUME_COPY=1 for this one start." >&2
      exit 1
    fi
    mv "$D.partial" "$D"
    echo "a new image: copied the volumes ($((NEED / 1024)) MB) to $D"
    ls -1 $C | sort | head -n -2 | while read -r d; do rm -rf "${C:?}/$d"; done
  fi
  : > /var/lib/rancher/k3s/agent/images/.cache.json   # another image ran here last: import this one's tarballs
  echo "$V" > $K/bento-image-version
fi
# sero's OIDC lane reads the service-account issuer anonymously.
exec /bin/k3s server --node-name="$NODE_NAME" --kube-apiserver-arg=anonymous-auth=true "$@"
