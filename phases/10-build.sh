# Runs in docker:27-cli with the Docker socket and /w mounted. Images no registry publishes.
set -eu
. /w/kit/env.sh
apk add -q git >/dev/null
cd /w
for x in "daedalus $DAEDALUS_TAG" "kobo $KOBO_TAG"; do
  set -- $x; [ -d $1 ] || git -c advice.detachedHead=false clone -q --depth 1 --branch $2 https://github.com/tenishai/$1; done
# The room's links to other apps (Chat, Work) and a log out that reaches them: our change to kobo, carried
# here until kobo has it. A new KOBO_TAG it no longer fits stops the build; CI checks that too.
P=/w/kit/patches/kobo-sidebar-links.patch
if git -C kobo apply --check $P 2>/tmp/patch.err; then git -C kobo apply $P
elif ! git -C kobo apply --check --reverse $P 2>/dev/null; then   # not already in this checkout either
  cat /tmp/patch.err; echo "patches/kobo-sidebar-links.patch does not apply to kobo $KOBO_TAG: remake it for that version"; exit 1
fi
# One Python base from PyPI (cabal with liminal inside, liminal, techne, daedalus without the
# Claude Agent SDK or Vertex, gojira); each service is a thin image on it (suite/Dockerfile).
v() { echo "${1#v}"; }
B="--build-arg CABAL=$(v $CABAL_TAG) --build-arg LIMINAL=$(v $LIMINAL_TAG) --build-arg TECHNE=$(v $TECHNE_TAG) --build-arg DAEDALUS=$(v $DAEDALUS_TAG) --build-arg GOJIRA=$(v $GOJIRA_TAG) --build-arg ERGON=$(v $ERGON_TAG) --build-arg ERGON_FROM=${ERGON_FROM:-}"
for t in base:bento-base:dev cabal:cabal:bento liminal:liminal:bento daedalus:daedalus-runtime:bento gojira-k8s:gojira-k8s:bento ergon-setup:ergon-setup:bento; do
  target=${t%%:*}; tag=${t#*:}
  docker buildx build --progress=plain --load $B --build-context daedalus-src=/w/daedalus --target $target -t $tag -f /w/kit/suite/Dockerfile /w/kit 2>&1 | grep -E '^#[0-9]+ (ERROR|DONE)|cabal [0-9]|error' | tail -3
done
# kobo on a kobo-base without gcloud (the published image carries ~720 MB of it).
# Its result is checked, not only that the tag exists: a kobo:bento from an earlier build would pass that.
kb() { docker buildx build --progress=plain --load "$@" >/tmp/kobo-build.log 2>&1 || { tail -40 /tmp/kobo-build.log; echo "kobo did not build"; exit 1; }; tail -4 /tmp/kobo-build.log; }
kb --build-arg GCLOUD= -t kobo-base:bento kobo/docker/base
kb --build-arg BASE_IMAGE=kobo-base:bento -t kobo:bento kobo
# kobo reads what the runtime carries from its tag, so it is also tagged with its version (issue 8).
docker tag daedalus-runtime:bento daedalus-runtime:$DAEDALUS_TAG
for i in bento-base:dev liminal:bento cabal:bento daedalus-runtime:bento gojira-k8s:bento ergon-setup:bento kobo:bento; do docker image inspect $i >/dev/null || { echo "missing $i"; exit 1; }; done
