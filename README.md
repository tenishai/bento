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
the install needs no network. After that it needs a route to your model, and to anything you
choose to connect in kobo (a vendor's tools, a public collection of skills). Use it on a machine
and network you trust: see the [known limits](SECURITY.md#known-limits).

## Start it

You need a Mac or Linux machine, Docker that allows `--privileged`, about 3 GiB of memory, about
11 GB of disk (the image plus its data), and a model: an API key from Anthropic or OpenAI, or a model
server you run (Ollama, LM Studio, llama.cpp, vLLM). The published image runs on x86_64 and arm64,
so Apple silicon Macs and arm64 servers pull the right one on their own. On a Mac it's tested with
colima; give its VM at least 3 GiB of memory (`colima start --memory 4`). Docker Desktop and Podman
are untested.

With Docker Compose:

```sh
git clone https://github.com/tenishai/bento && cd bento
docker compose up -d
```

Or with `docker run`:

```sh
docker run -d --name bento --privileged --restart unless-stopped -p 127.0.0.1:8080:80 \
  --add-host host.docker.internal:host-gateway \
  -v bento-data:/var/lib/rancher/k3s -v "$PWD/config:/config" \
  ghcr.io/tenishai/bento:latest
```

Neither needs any settings. You tell kobo where your model is when it opens.

**The first start takes about 4 minutes** on a fast machine and connection: about 1 minute to
download the 1.6 GB image, then about 3 for bento to install itself. With 2 processors, the install
takes about 6. The command returns once the
download is done, and the install carries on in the background. Until it finishes, `docker ps` shows
`health: starting` and the web page may not load. To watch it work:

```sh
tail -f config/logs/install-*.log     # appears about a minute after the container starts
```

When `docker ps` shows `healthy`, open http://localhost:8080. Later starts take about 2 minutes.
The guide lists [what each step does](docs/guide.md#what-happens-on-the-first-start).

## Give it a model

kobo's first page asks where your model comes from. There are two ways:

- **An API key** from Anthropic or OpenAI. Paste it; kobo can tell whose it is. Their models run your
  agents, and the use is billed to your account with them.
- **A model you run yourself.** kobo looks for Ollama and LM Studio on this machine and finds them
  without being told. For a server somewhere else, give its address: anything that answers the way
  OpenAI's API does (llama.cpp, vLLM, a company gateway).

kobo picks one model to start with, checks that it answers, and then you make your first agent.
More models are added later in kobo under **Admin, Models**.

Two things about a model server on this machine:

- From inside the box, this machine is `host.docker.internal`, not `localhost`.
- On Linux the box reaches this machine over Docker's own network, so the server has to listen
  there too and not only on `127.0.0.1`. For Ollama that is `OLLAMA_HOST=0.0.0.0`.

To answer that page ahead of time, copy `.env.example` to `.env` and [set a model](#the-model) in it
before the first start. If kobo takes that model, bento also makes `onigiri`, the room's concierge.

## Who can use it

**This start has no sign-in.** bento listens only on the machine it runs on, and whoever opens kobo
there runs it: kobo's admin panel (Integrations, Models, Skills, People, Usage) is in the menu at
the bottom left.

To use bento from other machines, turn on [sign-in and https](docs/guide.md#sign-in-and-https). In
`.env`, with this machine's LAN address in place of `192.168.1.20`:

```sh
BENTO_LISTEN=192.168.1.20:8443:443
ROOM_URL=https://192.168.1.20:8443
ADMIN_PASSWORD='choose-your-own'
```

Run `docker compose up -d` again; bento keeps its data and sets up sign-in on that start. Trust
`config/ca.crt` once (the box makes its own certificate), open the `ROOM_URL` and sign in as
`admin@tenish.ai`. That account is then kobo's admin. The address must work from inside the
container too, so not `localhost`. Without `ADMIN_PASSWORD` the password is `k0b0`; set your own
on any network you share.

To put an agent in your Slack workspace, see [Slack](docs/guide.md#slack) in the guide.
To let your own assistant work in the room, see [Connect your assistant](docs/guide.md#connect-your-assistant).

## Say hello

Open an agent in kobo and use its **Chat** tab. From a terminal, with the name of an agent you made
(or `onigiri`, the concierge a box gets when kobo takes the model in its settings):

```sh
docker exec bento bento-cbl dispatch onigiri 'Who are you?'
```

`docker exec bento bento-check` checks every service and has an agent answer. When the settings
name a model it also checks cabal's own helpers; one of those checks fetches `example.com`, so
that one fails on a box with no internet.

The [user guide](docs/guide.md) covers the rest: [making an agent](docs/guide.md#make-an-agent),
[settings](docs/guide.md#settings), [where your data is](docs/guide.md#where-your-data-is),
[upgrading](docs/guide.md#upgrade), [backups](docs/guide.md#back-up-and-restore),
[removing it](docs/guide.md#stop-or-remove-it) and [troubleshooting](docs/guide.md#troubleshooting).

## The model

This section is for setting the model in `.env` or with `-e`, ahead of the first start.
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
| OpenAI | `MODEL_ID=openai/<model>` `MODEL_API_KEY=<key>` |

- `MODEL_BASE` is only for a self-hosted server. Leave it empty for the hosted ones. `<host>` is
  the server's address on your network, or `host.docker.internal` for this machine; `localhost`
  means the container itself.
- Anthropic, OpenAI, OpenRouter and a self-hosted server answer kobo's first page for you.
  `gemini/` is refused at start, because kobo doesn't take Gemini; reach Gemini models through
  OpenRouter.
- `MODEL_ID` is a litellm model route. A name without one of the prefixes above
  (`gemma-4-26b-a4b`, `Qwen/Qwen3-8B`) is taken as a self-hosted server's and gets `openai/`.
  A self-hosted name that itself starts with `openai/` needs it twice: `openai/openai/gpt-oss-20b`.
- The key is kept in Kubernetes Secrets: one that cabal's helpers read, and kobo's own, from which
  the gateway is set up. It is not written to a ConfigMap or the image. An agent never holds
  it: each agent calls the gateway with a key of its own, which you can limit in kobo.
- Tested with `gemma-4-26b-a4b` and `Qwen4-35B-A3B` on llama.cpp, and Claude Haiku 5.5 through
  OpenRouter (`openrouter/anthropic/claude-haiku-5.5`). kobo's first page is tested with an
  Anthropic key and with Ollama. A small model may fail the persona checks, and may not manage
  to use tools.

## Not included

gojira's and stack's cloud deployment, and [noto](https://github.com/tenishai/noto) (metrics,
logs and dashboards).

## License

MIT. Copyright (c) 2026 tenish and the bento contributors. See [LICENSE](LICENSE). The image
also contains third-party software under its own licenses, listed in [NOTICE](NOTICE).

[User guide](docs/guide.md) · [How it fits together](docs/architecture.md) · [Building the image](docs/building.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Getting help](SUPPORT.md) · [Security](SECURITY.md)
