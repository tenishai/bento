# bento

**The whole tenish agent suite in one container: start it, open a web page, make an agent.**

[![CI](https://github.com/tenishai/bento/actions/workflows/ci.yml/badge.svg)](https://github.com/tenishai/bento/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Image](https://img.shields.io/badge/image-ghcr.io%2Ftenishai%2Fbento-2496ED)](https://github.com/tenishai/bento/pkgs/container/bento)

bento installs and wires a set of open-source services for running AI agents inside one Docker
container. Every image it needs is baked in, so the install needs no network. Only [ergon](docs/guide.md#ergon),
which is optional, is downloaded, when you approve setting it up. When bento is up,
[kobo](https://github.com/tenishai/kobo)'s first page asks where your model is.

| Inside | What it does |
|---|---|
| [kobo](https://github.com/tenishai/kobo) | The web page where you compose and run agents |
| [cabal](https://github.com/tenishai/cabal) | Passes work between agents and issues their short-lived tokens |
| [Open WebUI](https://github.com/open-webui/open-webui) | Chat, where you make agents and work with them by talking |
| [agentgateway](https://agentgateway.dev) | The gateway to your agents' tools and models |
| [sero](https://github.com/tenishai/sero) | Secrets, on OpenBao |
| [bab](https://github.com/tenishai/bab) | Decides what an agent is allowed to do, on OpenFGA |

## You need

- A Mac or Linux machine, and Docker that allows `--privileged`. The image runs on x86_64 and
  arm64; Docker pulls the right one.
- About 3 GiB of memory and 11 GB of disk. On a Mac it's tested with colima: give its VM at least
  3 GiB (`colima start --memory 4`). Docker Desktop and Podman are untested.
- A model: an Anthropic or OpenAI API key, or a server you run (Ollama, LM Studio, llama.cpp, vLLM).

## Quick start

```sh
git clone https://github.com/tenishai/bento && cd bento
docker compose up -d
tail -f config/logs/install-*.log     # watch the install; appears after about a minute
```

The first start takes 4 to 6 minutes after the download. When `docker ps` shows `healthy`, open
<http://localhost:8080>. A restart takes 1 to 1.5 minutes.

Have Claude Code? [It can install bento for you](docs/install-with-claude-code.md).

Prefer `docker run`? The [guide](docs/guide.md#what-happens-on-the-first-start) has the command
and what each install step does.

The **Chat** link in kobo's sidebar opens [Chat](docs/guide.md#chat), at http://127.0.0.1:8081, where
you can make agents and work with them by talking.

## Give it a model

kobo's first page asks. Paste an Anthropic or OpenAI key, or pick a model server: kobo finds
Ollama and LM Studio on this machine by itself, and takes the address of any OpenAI-style server.
To answer that page ahead of time, [set a model](docs/guide.md#the-model) in `.env`.

## Say hello

Open an agent in kobo and use its **Chat** tab, or from a terminal:

```sh
docker exec bento bento-cbl dispatch <agent-name> 'Who are you?'
docker exec bento bento-check          # checks every service and has an agent answer
```

## Before you share it

This start has **no sign-in**: bento listens only on this machine, and whoever opens kobo there
is its admin. To use it from other machines, turn on
[sign-in and https](docs/guide.md#sign-in-and-https). Use it on a machine and network you trust;
see the [known limits](SECURITY.md#known-limits).

To put an agent in your Slack workspace, see [Slack](docs/guide.md#slack). To let your own
assistant work in the room, see [Connect your assistant](docs/guide.md#connect-your-assistant).

## Documentation

| | |
|---|---|
| [Install with Claude Code](docs/install-with-claude-code.md) | What to say to Claude, what it does, and what you do yourself |
| [User guide](docs/guide.md) | Settings, making an agent, Slack, data, upgrades, backups, troubleshooting |
| [How it fits together](docs/architecture.md) | The services, how a request travels, and what happens at boot |
| [Building the image](docs/building.md) | What each folder holds and how the image is made |
| [Changelog](CHANGELOG.md) | What changed in each release |
| [Contributing](CONTRIBUTING.md) · [Getting help](SUPPORT.md) · [Security](SECURITY.md) | |

Not included: gojira's and stack's cloud deployment, and [noto](https://github.com/tenishai/noto)
(metrics, logs and dashboards).

## License

MIT. Copyright (c) 2026 tenish and the bento contributors. See [LICENSE](LICENSE). The image also
contains third-party software under its own licenses, listed in [NOTICE](NOTICE).
