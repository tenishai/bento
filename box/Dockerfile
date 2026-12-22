# bento: k3s with the suite baked in.
# build.sh adds /opt/bento/images/bento-images.tar (every image the suite runs) after a seed boot.
ARG K3S_TAG=v1.36.3-k3s1
# gVisor, for pods that run untrusted code (RuntimeClass gvisor, box/manifests/bento-gvisor.yaml).
# A dated release, checked against the sha512 pinned here for each processor.
FROM alpine:3.23 AS gvisor
ARG GVISOR_RELEASE=20261222.0
ARG GVISOR_SHA512_X86_64=f8ce54cdfd63a4c2a95bc07f38b7b0f6a96c06bc2f7031d8390c1f6745bb6202f74694adae80c803128c4d7364e6e6f42d4bd5889f9df61070e04c022352cbfd
ARG GVISOR_SHA512_AARCH64=72e4bb6e120755991e43f2b6255447dfa61625d97f69e543edf8a81b01625287a0b873deddfbdcd0761015eda144d6ed63243aea0135b8b3e37034127464a4f7
RUN apk add -q --no-cache tar zstd \
 && A=$(uname -m) && case $A in x86_64) S=$GVISOR_SHA512_X86_64 ;; aarch64) S=$GVISOR_SHA512_AARCH64 ;; *) echo "no gVisor for $A"; exit 1 ;; esac \
 && wget -q -O /tmp/g.tar.zstd "https://storage.googleapis.com/gvisor/releases/release/$GVISOR_RELEASE/$A/gvisor.tar.zstd" \
 && echo "$S  /tmp/g.tar.zstd" | sha512sum -c - \
 && mkdir /out && tar --zstd -xf /tmp/g.tar.zstd -C /out

FROM rancher/k3s:${K3S_TAG}
# source links the ghcr.io package to this repo. The rest replace k3s's own labels;
# licenses is empty because no short expression covers the image. NOTICE lists them.
LABEL org.opencontainers.image.source=https://github.com/tenishai/bento \
      org.opencontainers.image.url=https://github.com/tenishai/bento \
      org.opencontainers.image.title=bento \
      org.opencontainers.image.description="The tenish suite for running AI agents, in one container" \
      org.opencontainers.image.licenses="" \
      org.opencontainers.image.version="" org.opencontainers.image.revision=""
COPY manifests/ /opt/bento/manifests/
# runsc keeps its helpers in gvisor-bin/ beside it; containerd finds the shim on PATH.
COPY --from=gvisor /out/ /usr/local/bin/
COPY entrypoint.sh /bin/bento-entrypoint
COPY bento-check bento-cbl healthy /bin/
HEALTHCHECK --interval=30s --timeout=10s --start-period=20m CMD ["/bin/healthy"]
ENTRYPOINT ["/bin/bento-entrypoint"]
