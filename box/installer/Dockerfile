# The bootstrap Job's image: the kit, its tools, the repos at their tags and the Helm charts.
# Build context: the kit's root (the root of tenishai/bento).
FROM bento-base:dev
ARG HELM=v3.19.0
ARG TARGETARCH
# The suite base (suite/Dockerfile) already has cbl, kubectl, jq and curl.
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends git >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && arch=${TARGETARCH:-$(dpkg --print-architecture)} && mkdir -p /opt/helm3 \
 && curl -fsSL https://get.helm.sh/helm-$HELM-linux-$arch.tar.gz | tar xz -C /tmp && mv /tmp/linux-$arch/helm /opt/helm3/helm \
 && rm -rf /tmp/linux-$arch && /opt/helm3/helm version --short
COPY env.sh /root/kit/env.sh
# Repos (manifests only) at the kit's pinned tags; nothing is cloned at run time.
RUN . /root/kit/env.sh && for x in "cabal $CABAL_TAG" "sero $SERO_TAG" "bab $BAB_TAG" "kobo $KOBO_TAG"; do \
      set -- $x; clone $1 $2 || { echo "could not clone tenishai/$1 at $2"; exit 1; }; done \
 && mkdir /charts && /opt/helm3/helm pull openbao --repo https://openbao.github.io/openbao-helm --version $OPENBAO_CHART -d /charts \
 && /opt/helm3/helm pull external-secrets --repo https://charts.external-secrets.io --version 2.6.0 -d /charts && ls /charts
COPY overlays /root/kit/overlays
COPY phases /root/kit/phases
COPY gojira-k8s /root/kit/gojira-k8s
COPY box/bootstrap.sh box/renew-login.sh /root/kit/box/
ENTRYPOINT ["bash", "/root/kit/box/bootstrap.sh"]
