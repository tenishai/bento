# Building bento

How the image is made, for people changing bento. To run it, see the [README](../README.md). For what
each service does and how they connect, see [How bento fits together](architecture.md).

## Build

You need Docker (BuildKit) on an x86_64 or arm64 machine that allows `--privileged`, about 25 GB free,
and network access to GitHub, PyPI, Docker Hub, ghcr.io, quay.io, cr.agentgateway.dev and the Helm chart
repos. A model ([settings](guide.md#the-model)) is optional. Without one, the install that runs
during the build talks to a stand-in (`box/stub-model.py`) that lists one model and answers every chat
with the same line, so the install still makes and starts `onigiri`; the build log ends that step with
what the install asked it for. With or without a model, the build fails if `onigiri` is not running at the end
of that step, so a real model that kobo won't take fails the build too: the log tail shows kobo's answer.
If kobo refused your model, fix the model settings, or build with no `MODEL_ID` to use the stand-in;
if the stand-in was used, the cause is in bento, kobo or `box/stub-model.py`. The image comes out the same either way. From the repo root:

```sh
tar -c --exclude=./.git --exclude=./.env --exclude=./config . | docker run --rm -i \
  -v /var/run/docker.sock:/var/run/docker.sock -e MODEL_ID -e MODEL_BASE -e MODEL_API_KEY -e ERGON_FROM \
  docker:27-cli sh -c 'mkdir -p /w/kit && tar -x -C /w/kit && sh /w/kit/box/build.sh'
```

To try an ergon that isn't released, set `ERGON_FROM` to a commit's archive
(`https://github.com/tenishai/ergon/archive/<commit>.tar.gz`). Leave it unset for the version in `env.sh`.

On a Mac, put `COPYFILE_DISABLE=1` in front of `tar`: without it macOS adds a hidden `._` file beside
every file that has extended attributes, and the room does not start on an image built with those in
it.

It makes `bento:dev` for the build machine's processor (amd64 or arm64), in about 13 minutes.
The build boots the suite once, so it does not cross-build: build the arm64 image on an arm64
machine. Nothing private is fetched: the build clones public
tenishai repos, installs our packages from PyPI and pulls public images. A key passed to the build
stays in the seed container, which is deleted; the image doesn't carry it.

The versions are pinned in `env.sh`: k3s v1.36.3, cabal v0.10.0,
techne v0.22.0, sero v0.1.6, bab v0.4.56, kobo v0.3.138, daedalus v0.19.1, gojira v1.10.6, ergon v0.6.0 (its setup page),
OpenBao chart 0.28.4, External Secrets chart 2.6.0, helm v3.19.0. agentgateway v1.8.1 is pinned in
`overlays/agentgateway/agentgateway.yaml`. gVisor release 20261222.0 is pinned in `box/Dockerfile`, with
the checksum of each processor's download.

Chat's images, Open WebUI v0.13.5 (slim) and valkey 8.1.13, are pinned in `overlays/chat/chat.yaml`.

kobo is built with one change of ours, `patches/kobo-sidebar-links.patch`: `sidebar_links` in its
config (the links phase 70 writes for Chat and Work) and a log out that ends the sign-in
page's session too. The build stops if the patch doesn't fit `KOBO_TAG`, and CI checks that. When
it doesn't, apply it to the new version with `git apply --3way` and write the patch again.

## What the build does

`build.sh` builds our images (phase 10) and the installer, boots a seed copy that installs
the suite once, exports every image the seed holds from its containerd (digests intact), and
commits `bento:dev` with them baked in. It takes about 13 minutes on
a desktop-class machine. Step by step:

1. `phases/10-build.sh` builds `suite/Dockerfile`: one `python:3.12-slim` base
   (`bento-base:dev`, 1.2 GB) with cabal, techne,
   daedalus (a2a, slack and aws extras; no Claude Agent SDK or Vertex) and gojira installed
   from PyPI at the kit's versions, plus kubectl, litestream and tini. `cabal:bento`,
   `daedalus-runtime:bento` and `gojira-k8s:bento` are thin images on it
   that set only the user, command and files, so the base is stored once. `ergon-setup:bento` is the
   same base with the `ergon` package added. It also builds
   kobo on a kobo-base without gcloud (`kobo:bento`, 726 MB; kobo's painted avatars fail
   with a warning and the agent still composes).
2. `box/installer/Dockerfile` builds `bento-installer:dev` on `bento-base:dev` (cbl, kubectl
   and jq come from it) and adds git, helm, the repos' manifests and the charts.
3. The box without images is built as `bento:seed` and started as `bento-seed`.
   Our images and the installer are imported into its containerd; its bootstrap Job
   installs the suite and pulls every published image.
4. An image with only a digest for a name is also tagged `name:bento-<12 digits of the digest>`, and
   only tagged names are exported (k3s adds `name@sha256:...` back on import). The images are exported with
   `ctr -n k8s.io images export --platform linux/<arch>` into `/opt/bento/images/`: k3s's own (`docker.io/rancher/*`) into `00-k3s-system.tar`,
   everything else into `bento-images.tar`. `docker save` would not do: it rewrites the
   manifests, so digest-pinned refs (OpenFGA) would no longer match.
5. A container is created from `bento:seed`, the image folder is copied into it, and
   it is committed as `bento:dev`. The seed is removed.

Check a new build with a fresh volume on a Docker `--internal` network (no internet, no
LAN): it should go healthy with `kubectl get events -A | grep -c "Successfully pulled"` at 0.

## The repo

| Path | What it is |
|---|---|
| `compose.yaml`, `.env.example` | The Docker Compose setup |
| `box/` | The container: Dockerfile, entrypoint, the boot Job's manifests, the build |
| `phases/` | The install steps the boot Job runs (30 cabal, 45 agentgateway, 50/55 sero, 60 bab, 65 sign-in, 70 kobo, 75 gojira-k8s, 80 Chat, 85 ergon's setup page, 90 restarts after an upgrade), and 99, the checks `bento-check` runs |
| `overlays/` | Our patches and manifests for each service |
| `patches/` | Our change to kobo, applied to its source before it is built |
| `env.sh` | Versions of every service, and the model settings |
| `suite/` | One Python base image with cabal, techne, daedalus and gojira from PyPI |
| `gojira-k8s/` | A prototype of gojira's `kubernetes` target: deploys the agents kobo composes |
| `tests/` | The fast checks CI runs |

## What's in `box/`

| File | What it does |
|---|---|
| `Dockerfile` | `rancher/k3s` plus gVisor's `runsc`, the manifests, entrypoint and the two helper commands |
| `entrypoint.sh` | Renders the manifests from the environment, links the baked images in, adds gVisor to containerd, starts k3s |
| `manifests/bento-bootstrap.yaml` | Namespace, cluster-admin service account, state PVC, the per-boot bootstrap Job, and the kobo token-renew CronJob |
| `manifests/bento-frontdoor.yaml` | Traefik ingress: port 80 to kobo |
| `manifests/bento-chat-port.yaml` | Traefik's port 8081, for Chat, and 8089, which only pods reach, for ergon's setup page to use sero |
| `manifests/bento-gvisor.yaml` | RuntimeClass `gvisor`, for pods that run untrusted code |
| `installer/Dockerfile` | The Job's image: kubectl, helm 3, `cbl`, the repos at the kit's tags, the OpenBao and External Secrets charts |
| `bootstrap.sh` | Runs phases 30-85, in three lanes side by side, then 90, against a persistent `/state` |
| `renew-login.sh` | Keeps the box's login to cabal alive and hands it to kobo (the token-renew CronJob) |
| `bento-check` | Runs phase 99 as a Job and prints the table |
| `bento-cbl` | cabal's CLI inside cabal-core, with kobo's operator token |
| `healthy` | The Docker health check: this boot's bootstrap Job completed |
| `build.sh` | The image build described above |

## How the box differs from a plain install

The phase scripts began as an installer for a plain k3s machine; these are the box's changes.

- `env.sh`: the model settings come from the environment;
  with `/charts` present (the installer image), Helm installs use the baked charts.
- `phases/50-sero.sh`: sero is deployed with `imagePullPolicy: IfNotPresent` (sero ships
  `Always`, which re-downloads a baked image).

Box-only behaviour:
- `bootstrap.sh` keeps cabal's login token, cabal's generated `k8s/` (its Fernet key) and
  OpenBao's init file on the `bootstrap-state` PVC, so a reboot reuses them.
- The entrypoint names the Job `bootstrap-<boot time>`, so it runs on every boot; each phase
  checks before it creates, so a finished install only unseals OpenBao.
- The entrypoint adds a dummy default route when there is none (k3s refuses to start
  without one) and passes `--kube-apiserver-arg=anonymous-auth=true`.
- The entrypoint writes `agent/etc/containerd/config-v3.toml.tmpl`, which adds gVisor's `runsc` to
  containerd for RuntimeClass `gvisor`. k3s doesn't detect gVisor by itself. It replaces any template
  already in the data volume, on every boot.
- The `kobo-token-renew` CronJob looks at the box's cabal login every hour. The login lasts 30 days and
  is renewed about weekly; one that has ended is replaced, which can restart cabal. kobo reads it only at
  start, so it restarts when the login changes.

## Publish

Images are tagged with the commit they were built from, and `latest`. A release's image also gets its
version. Build on an x86_64 and an arm64 machine from the same commit, push each under its own tag, then join them under the
commit's tag so Docker pulls the one for its machine and the run commands don't change:

```sh
C=$(git rev-parse --short HEAD); I=ghcr.io/tenishai/bento
docker tag bento:dev $I:$C-amd64 && docker push $I:$C-amd64   # on the x86_64 machine
docker tag bento:dev $I:$C-arm64 && docker push $I:$C-arm64   # on the arm64 machine
docker buildx imagetools create -t $I:$C -t $I:latest $I:$C-amd64 $I:$C-arm64
docker buildx imagetools create -t $I:v0.3.0 $I:$C            # a release: its git tag, on the same commit
```
