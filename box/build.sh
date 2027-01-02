# Build bento:dev on a Docker host. Run in docker:27-cli with the Docker socket, the kit
# at /w/kit (the root of tenishai/bento), and the model settings in the environment:
#   tar -c --exclude=./.git --exclude=./.env --exclude=./config . | docker run --rm -i -v /var/run/docker.sock:/var/run/docker.sock -e MODEL_BASE -e MODEL_ID -e ERGON_FROM \
#     docker:27-cli sh -c 'mkdir -p /w/kit && tar -x -C /w/kit && sh /w/kit/box/build.sh'
# The images are frozen from a seed boot: the suite is installed once with network, and
# everything its pods pulled is exported from the seed's containerd, digests intact (a digest-only name goes as a tag: step 4).
set -eu
# The model is optional: with none, the seed boot uses a stand-in (step 3), and the image is the same.
: "${MODEL_ID:=}" "${MODEL_BASE:=}" "${MODEL_API_KEY:=}"
export MODEL_ID MODEL_BASE MODEL_API_KEY
# The seed's key (if any) stays in the seed: bento:dev is made from a fresh container of the seed image.
K=/w/kit; SEED=bento-seed
# The image is for the processor of the Docker host that builds it (amd64 or arm64): the seed boot
# runs the suite, so a build for another processor would run it under emulation.
P=linux/$(docker version -f '{{.Server.Arch}}')
echo "== building for $P"
echo "== 1. our images (phase 10) and the installer"
sh $K/phases/10-build.sh
INST=$(docker build -q -f $K/box/installer/Dockerfile -t bento-installer:dev $K)
echo "== 2. the box without images"
docker build -q -t bento:seed $K/box
echo "== 3. seed boot"
docker rm -f -v $SEED >/dev/null 2>&1 || true
# With no model given, the seed talks to a stand-in (box/stub-model.py) on the build machine, so the
# install still makes and starts onigiri and the whole agent path is exercised. It ships nothing:
# the image is made from a fresh container of the seed image, so it carries no model setting.
STUB=bento-stub-model STANDIN=
docker rm -f $STUB >/dev/null 2>&1 || true
trap 'docker rm -f $STUB >/dev/null 2>&1 || true' EXIT
if [ -z "$MODEL_ID" ]; then
  docker run -d --name $STUB --entrypoint python3 bento-base:dev -c "$(cat $K/box/stub-model.py)" >/dev/null
  IP=$(docker inspect -f '{{with index .NetworkSettings.Networks "bridge"}}{{.IPAddress}}{{end}}' $STUB)
  [ -n "$IP" ] || { echo "the stand-in model has no address on Docker's default bridge"; exit 1; }
  MODEL_BASE=http://$IP:8000/v1 MODEL_ID=openai/bento-stub STANDIN=1
  echo "no model given: the seed uses the stand-in at $MODEL_BASE"
fi
# CHAT_URL: Chat is installed too, which is what pulls its images.
docker run -d --name $SEED --privileged --tmpfs /run --tmpfs /var/run -e MODEL_BASE -e MODEL_ID -e MODEL_API_KEY -e CHAT_URL=http://127.0.0.1:8081 bento:seed >/dev/null
until docker exec $SEED kubectl get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
RT=$(grep -o 'DAEDALUS_TAG=v[0-9.]*' $K/env.sh | cut -d= -f2)   # the runtime's version tag (phase 10)
docker save bento-installer:dev cabal:bento daedalus-runtime:bento daedalus-runtime:$RT kobo:bento gojira-k8s:bento ergon-setup:bento \
  | docker exec -i $SEED ctr -n k8s.io images import - >/dev/null
# The seed boot has no ROOM_URL, so nothing pulls Dex (phase 65); pull it here to bake it in.
docker exec $SEED ctr -n k8s.io images pull --platform $P "$(grep -o 'docker.io/dexidp/dex:[^ ]*' $K/overlays/dex/dex.yaml)" >/dev/null
B=$(docker exec $SEED cat /run/bento-boot)
until docker exec $SEED kubectl -n bento get job bootstrap-$B -o jsonpath='{.status.conditions[*].type}' 2>/dev/null | grep -q -E 'Complete|Failed'; do sleep 10; done
# What the install asked the stand-in for, if it was used.
if docker inspect $STUB >/dev/null 2>&1; then docker logs $STUB 2>&1 | sort | uniq -c | sort -rn | head -20; docker rm -f $STUB >/dev/null; fi
docker exec $SEED kubectl -n bento get job bootstrap-$B -o jsonpath='{.status.conditions[*].type}' | grep -q Complete \
  || { docker exec $SEED kubectl -n bento logs job/bootstrap-$B --tail=40; echo "seed bootstrap failed"; exit 1; }
# Phase 70 passes without onigiri when kobo won't take the model, which a running box needs and a
# build doesn't: a seed boot given a model, the stand-in or a real one, must end with onigiri up.
if [ -n "$MODEL_ID" ] && [ -z "$(docker exec $SEED kubectl -n onigiri get deploy onigiri -o jsonpath='{.status.availableReplicas}' 2>/dev/null)" ]; then
  docker exec $SEED kubectl -n bento logs job/bootstrap-$B --tail=40
  echo "the seed boot finished without onigiri running. Ignore any \"next start tries again\" above: a build starts once. See kobo's answer above."
  if [ -n "$STANDIN" ]; then echo "This build used the stand-in model, so the cause is in bento, kobo or box/stub-model.py, not in your settings."
  else echo "If kobo refused the model, fix MODEL_ID, MODEL_BASE or MODEL_API_KEY, or build with no MODEL_ID to use the stand-in."; fi
  exit 1
fi
echo "== 4. freeze every image the seed holds"
# k3s's own images go in a small tarball that sorts first: k3s starts its system pods while
# the big import is still running, and without this they pull from the network.
# k3s's import retags every name in a tarball as name:tag and fails the whole file on a digest-only
# name (name@sha256:...), and a file that fails is never recorded in .cache.json, so it is imported
# again at every start. So each digest-only image gets a tag too (name:bento-<12 digits of the
# digest>), and only tagged names are exported. On import, k3s adds name@digest back for each
# tagged image, so a pod that names an image by digest still finds it with no network.
docker exec -i $SEED sh -s "$P" <<'FREEZE'
set -eu
P=$1
# A name with a tag: the last path part of what comes before any @ has a colon.
tagged() { b=${1%%@*}; case ${b##*/} in *:*) return 0 ;; *) return 1 ;; esac; }
mkdir -p /opt/bento/images
for r in $(ctr -n k8s.io images ls -q | grep -v "^sha256:"); do
  tagged "$r" && continue
  case $r in *@sha256:?*) ;; *) echo "image $r has neither a tag nor a digest: cannot tag it"; exit 1 ;; esac
  n=${r%%@*}:bento-$(printf '%s' "${r##*@sha256:}" | cut -c1-12)
  ctr -n k8s.io images tag --force "$r" "$n" >/dev/null || { echo "could not tag the digest-only image $r as $n: it would be left out of the tarballs"; exit 1; }
  echo "tagged $r as $n"
done
SYS= REST=
for r in $(ctr -n k8s.io images ls -q | grep -v "^sha256:"); do
  tagged "$r" || continue
  case $r in docker.io/rancher/*) SYS="$SYS $r" ;; *) REST="$REST $r" ;; esac
done
[ -n "$SYS" ] && [ -n "$REST" ] || { echo "no images to export (k3s: '$SYS', others: '$REST')"; exit 1; }
# Every name must now be covered: a digest-only name is left out of the tarballs only if a tag has its digest.
for r in $(ctr -n k8s.io images ls -q | grep -v "^sha256:"); do
  tagged "$r" && continue
  n=${r%%@*}:bento-$(printf '%s' "${r##*@sha256:}" | cut -c1-12)
  case " $SYS $REST " in *" $n "*) ;; *) echo "the digest-only image $r is in no tarball"; exit 1 ;; esac
done
ctr -n k8s.io images export --platform "$P" /opt/bento/images/00-k3s-system.tar $SYS
ctr -n k8s.io images export --platform "$P" /opt/bento/images/bento-images.tar $REST
ls -l /opt/bento/images
FREEZE
# The boot Job names the installer by digest (see entrypoint.sh).
docker exec $SEED sh -c "echo docker.io/library/bento-installer@$INST > /opt/bento/images/installer.ref"
docker rm -f bento-final >/dev/null 2>&1 || true
docker create --name bento-final bento:seed >/dev/null
docker cp $SEED:/opt/bento/images - | docker cp - bento-final:/opt/bento/
docker commit bento-final bento:dev >/dev/null
# -v: the seed's k3s data is an unnamed volume of about 7 GB, and without it every build leaves one behind.
docker rm -f -v bento-final $SEED >/dev/null
docker image ls bento:dev
