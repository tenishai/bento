# bento

bento runs the tenish suite, a set of open-source services for running AI agents, in one
container. It installs itself, and kobo's first page asks where your model is.

| Service | What it does |
|---|---|
| [kobo](https://github.com/tenishai/kobo) | The web page where you compose and run agents |
| [cabal](https://github.com/tenishai/cabal) | Passes work between agents and issues their short-lived tokens |
| [liminal](https://github.com/tenishai/liminal) | The gateway to the tools of cabal's own helpers |
| [agentgateway](https://agentgateway.dev) | The gateway to your agents' tools and models, set up by kobo |
| [sero](https://github.com/tenishai/sero) | Secrets, on OpenBao |
| [bab](https://github.com/tenishai/bab) | Decides what an agent is allowed to do, on OpenFGA |

Inside, it is a single-node k3s in a privileged Docker container. Every image is baked in, so
a run needs no network except a route to your model. Use it on a machine and network you
trust: see the [known limits](SECURITY.md#known-limits).

## Start it

You need Linux on x86_64, Docker that allows `--privileged`, about 3 GiB of memory, about 11 GB
of disk (the image plus its data), and a model. The published image is for x86_64 only. An arm64
one, for Apple silicon Macs and arm64 servers, is being tested; until it is published you can
[build it](docs/building.md#build) on an arm64 machine. Docker Desktop and Podman are untested.

With Docker Compose:

```sh
git clone https://github.com/tenishai/bento && cd bento
docker compose up -d
```

Or with `docker run`:

```sh
docker run -d --name bento --privileged --restart unless-stopped -p 127.0.0.1:8080:80 \
  -v bento-data:/var/lib/rancher/k3s -v "$PWD/config:/config" \
  -e MODEL_BASE=http://<host>:<port>/v1 -e MODEL_ID=<the name it serves> \
  ghcr.io/tenishai/bento:latest
```

`<host>` is your model server's address on the network. `localhost` won't work, even for a
server on the same machine: inside the container it means the container. Use the machine's
LAN address, and have the server listen on it.

**The first start takes about 4 minutes** on a fast machine and connection: about 1 minute to
download the 1.6 GB image, then about 3 for bento to install itself. With 2 processors, the install
takes about 6. The command returns once the
download is done, and the install carries on in the background. Until it finishes, `docker ps` shows
`health: starting` and the web page may not load. To watch it work:

```sh
tail -f config/logs/install-*.log     # appears about a minute after the container starts
```

When `docker ps` shows `healthy`, open http://localhost:8080. kobo asks where your model is: paste an
API key from Anthropic or OpenAI, or pick a model you run yourself. It finds Ollama and LM Studio on
this machine without being told. Then make your first agent. Later starts take about 2 minutes.

To answer that page ahead of time, copy `.env.example` to `.env` and [set a model](#the-model) in it
before the first start. bento then also makes a sample agent, `onigiri`.
The guide lists [what each step does](docs/guide.md#what-happens-on-the-first-start).

**This start has no sign-in**, so it listens only on the machine it runs on, and whoever opens it
runs it: the admin panel (Integrations, Models, Skills, People, Usage) is in the menu at the bottom
left. To use bento from
other machines, turn on [sign-in and https](docs/guide.md#sign-in-and-https). You then sign in as
`admin@tenish.ai` with password `k0b0` unless you set your own, which you should on any network
you share.

## Say hello

Open an agent in kobo and use its **Chat** tab. From a terminal, with the name of an agent you made
(or `onigiri`, the sample agent a box started with a model in its settings has):

```sh
docker exec bento bento-cbl dispatch onigiri 'Who are you?'
```

`docker exec bento bento-check` checks every service and calls the model. One check fetches
`example.com`, so that one fails on a box with no internet.

The [user guide](docs/guide.md) covers the rest: [making an agent](docs/guide.md#make-an-agent),
[settings](docs/guide.md#settings), [where your data is](docs/guide.md#where-your-data-is),
[upgrading](docs/guide.md#upgrade), [backups](docs/guide.md#back-up-and-restore),
[removing it](docs/guide.md#stop-or-remove-it) and [troubleshooting](docs/guide.md#troubleshooting).

## The model

A model in the settings is optional. Without one, kobo asks on its first page and your agents use
what you give it there; more models are added in kobo under **Admin, Models**. With one, bento
answers that page for you, and cabal's own helpers (the archivist and the librarian) use it too.
Those two helpers have no model in a box started without this setting; your agents do not need them.

| Model | Settings |
|---|---|
| Self-hosted, OpenAI-style (llama.cpp, vLLM, Ollama `/v1`) | `MODEL_BASE=http://<host>:<port>/v1` `MODEL_ID=<the name it serves>` |
| The same server, with an API key | add `MODEL_API_KEY=<key>` |
| Anthropic | `MODEL_ID=anthropic/<model>` `MODEL_API_KEY=<Console API key>` |
| OpenRouter | `MODEL_ID=openrouter/<provider>/<model>` `MODEL_API_KEY=<key>` |
| Gemini API | `MODEL_ID=gemini/<model>` `MODEL_API_KEY=<key>` |
| OpenAI | `MODEL_ID=openai/<model>` `MODEL_API_KEY=<key>` |

- `MODEL_BASE` is only for a self-hosted server. Leave it empty for the hosted ones.
- `MODEL_ID` is a litellm model route. A name without one of the prefixes above
  (`gemma-4-26b-a4b`, `Qwen/Qwen3-8B`) is taken as a self-hosted server's and gets `openai/`.
  A self-hosted name that itself starts with `openai/` needs it twice: `openai/openai/gpt-oss-20b`.
- The key goes into a Kubernetes Secret that cabal and the agents read. It is not written to
  a ConfigMap, the image, or the agents' plain environment.
- Tested with `gemma-4-26b-a4b` and `Qwen4-35B-A3B` on llama.cpp, and Claude Haiku 5.5 through
  OpenRouter (`openrouter/anthropic/claude-haiku-5.5`). A small model may fail the
  persona checks.

## Not included

gojira's and stack's cloud deployment, and [noto](https://github.com/tenishai/noto) (metrics,
logs and dashboards).

## License

MIT. Copyright (c) 2026 tenish and the bento contributors. See [LICENSE](LICENSE). The image
also contains third-party software under its own licenses, listed in [NOTICE](NOTICE).

[User guide](docs/guide.md) · [Building the image](docs/building.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Getting help](SUPPORT.md) · [Security](SECURITY.md)
