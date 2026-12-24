# One Python base for the suite, installed from PyPI; each service is a thin image on top of
# it that only sets its user, command and files, so the base layers are stored once.
# Build context: the kit's root. --build-context daedalus=<daedalus checkout at DAEDALUS_TAG>
# supplies the runtime's docker/ scripts. Targets: base, cabal, liminal, daedalus, ergon-setup, gojira-k8s.
FROM scratch AS daedalus-src

FROM python:3.12-slim AS base
ARG KUBECTL_VERSION=v1.36.0
# BuildKit sets TARGETARCH to the machine's (or --platform's) processor; a plain build asks dpkg.
ARG TARGETARCH
ARG CABAL=0.7.1 LIMINAL=0.12.0 TECHNE=0.21.0 DAEDALUS=0.19.1 GOJIRA=1.10.6
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends curl ca-certificates tini jq procps \
 && rm -rf /var/lib/apt/lists/* \
 && arch=${TARGETARCH:-$(dpkg --print-architecture)} \
 && curl -fsSLo /usr/local/bin/kubectl https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${arch}/kubectl \
 && chmod +x /usr/local/bin/kubectl && kubectl version --client \
 && curl -fsSL https://github.com/benbjohnson/litestream/releases/download/v0.3.13/litestream-v0.3.13-linux-${arch}.tar.gz \
    | tar -xz -C /usr/local/bin litestream && litestream version
# daedalus without the Claude Agent SDK or Vertex; liminal with its aws extra; cabal with liminal.
RUN pip install --no-cache-dir "tenish-cabal[mcp]==${CABAL}" "tenish-liminal[aws]==${LIMINAL}" \
      "tenish-techne[vectors]==${TECHNE}" "tenish-daedalus[a2a,slack,aws]==${DAEDALUS}" "tenish-gojira==${GOJIRA}" \
 && python -c "import cabal, liminal, liminal.server, techne, daedalus, gojira; print('cabal', cabal.__version__, 'liminal', liminal.__version__, 'techne', techne.__version__)"
RUN useradd --uid 10001 --create-home agent && useradd --uid 10002 --create-home liminal

FROM base AS cabal
ENV CABAL_DB_URL="sqlite+aiosqlite:////data/cabal.db" CABAL_DATA_DIR="/data"
WORKDIR /app
RUN mkdir -p /data && chown -R agent:agent /data /app
USER agent
EXPOSE 7400
CMD ["cbl", "daemon", "up", "--host", "0.0.0.0", "--port", "7400", "--config", "/app/identity.toml"]

FROM base AS liminal
WORKDIR /app
USER liminal
EXPOSE 9100
CMD ["liminal", "serve", "--host", "0.0.0.0", "--port", "9100"]

FROM base AS daedalus
COPY --from=daedalus-src docker/seeder.py docker/bundle_pull.py docker/run.sh docker/entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/run.sh
ENV TECHNE_HOME=/techne
RUN mkdir -p /techne && chown agent:agent /techne
VOLUME /techne
USER agent
RUN python -c "from techne.core.embeddings import _get_embedding_model; list(_get_embedding_model().embed(['warm the cache']))" \
 && python -c "from techne.core.embeddings import _get_embedding_model; list(_get_embedding_model(allow_download=False).embed(['build proof']))"
EXPOSE 8080
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD ["/bundle"]

# ergon's setup helper (phase 85). Its suite packages are in the base already, so only ergon is added.
FROM base AS ergon-setup
ARG ERGON=0.3.0
# Another place to install it from (a branch's archive on GitHub), for trying an unreleased one.
ARG ERGON_FROM=
RUN pip install --no-cache-dir --no-deps "${ERGON_FROM:-tenish-ergon==${ERGON}}" && ergon setup serve --help >/dev/null
USER 10001
WORKDIR /state
EXPOSE 8090
CMD ["ergon", "setup", "serve", "--listen", "0.0.0.0:8090"]

FROM base AS gojira-k8s
COPY gojira-k8s/gojira_k8s.py /app/gojira_k8s.py
USER 10001
WORKDIR /app
EXPOSE 8080
CMD ["python", "/app/gojira_k8s.py"]
