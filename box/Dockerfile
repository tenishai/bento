# bento: k3s with the suite baked in.
# build.sh adds /opt/bento/images/bento-images.tar (every image the suite runs) after a seed boot.
ARG K3S_TAG=v1.36.3-k3s1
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
COPY entrypoint.sh /bin/bento-entrypoint
COPY bento-check bento-cbl healthy /bin/
HEALTHCHECK --interval=30s --timeout=10s --start-period=20m CMD ["/bin/healthy"]
ENTRYPOINT ["/bin/bento-entrypoint"]
