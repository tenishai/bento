# Runs in docker:27-cli with the Docker socket and /w mounted. Images no registry publishes.
set -eu
. /w/kit/env.sh
apk add -q git >/dev/null
cd /w
for x in "daedalus $DAEDALUS_TAG" "kobo $KOBO_TAG"; do
  set -- $x; [ -d $1 ] || git -c advice.detachedHead=false clone -q --depth 1 --branch $2 https://github.com/tenishai/$1; done
# One Python base from PyPI (cabal with liminal inside, liminal, techne, daedalus without the
# Claude Agent SDK or Vertex, gojira); each service is a thin image on it (suite/Dockerfile).
v() { echo "${1#v}"; }
B="--build-arg CABAL=$(v $CABAL_TAG) --build-arg LIMINAL=$(v $LIMINAL_TAG) --build-arg TECHNE=$(v $TECHNE_TAG) --build-arg DAEDALUS=$(v $DAEDALUS_TAG) --build-arg GOJIRA=$(v $GOJIRA_TAG)"
for t in base:bento-base:dev cabal:cabal:bento liminal:liminal:bento daedalus:daedalus-runtime:bento gojira-k8s:gojira-k8s:bento; do
  target=${t%%:*}; tag=${t#*:}
  docker buildx build --progress=plain --load $B --build-context daedalus-src=/w/daedalus --target $target -t $tag -f /w/kit/suite/Dockerfile /w/kit 2>&1 | grep -E '^#[0-9]+ (ERROR|DONE)|cabal [0-9]|error' | tail -3
done
# kobo on a kobo-base without gcloud (the published image carries ~720 MB of it).
(cd kobo && docker buildx build --progress=plain --load --build-arg GCLOUD= -t kobo-base:bento docker/base 2>&1 | tail -4)
(cd kobo && docker buildx build --progress=plain --load --build-arg BASE_IMAGE=kobo-base:bento -t kobo:bento . 2>&1 | tail -4)
# kobo reads what the runtime carries from its tag, so it is also tagged with its version (issue 8).
docker tag daedalus-runtime:bento daedalus-runtime:$DAEDALUS_TAG
for i in bento-base:dev liminal:bento cabal:bento daedalus-runtime:bento gojira-k8s:bento kobo:bento; do docker image inspect $i >/dev/null || { echo "missing $i"; exit 1; }; done
