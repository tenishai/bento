# How bento fits together

For people changing bento, or building on it: what each service in the box does, how an agent's work
moves between them, and what happens at boot. To run bento, see the [README](../README.md) and the
[user guide](guide.md). To build the image, see [Building bento](building.md).

## The services

| Service | Role in the box |
|---|---|
| [kobo](https://github.com/tenishai/kobo) | The web page: compose, deploy, teach and chat with agents, and the admin panel (Integrations, Models, Skills, People, Usage) |
| [cabal](https://github.com/tenishai/cabal) | Passes work between agents and issues their short-lived tokens. Its own helpers (the archivist and the librarian) use the model in the settings, if one is set |
| [agentgateway](https://agentgateway.dev) | Each agent's gateway to models and MCP tools, set up by kobo. Each agent calls it with its own key, which has a monthly spend limit |
| [sero](https://github.com/tenishai/sero) and OpenBao | Secrets: each agent's model key and the pass that lets agents talk to each other |
| [bab](https://github.com/tenishai/bab), OpenFGA and Postgres | One allow, approve or deny check per tool call |
| gojira-k8s | A prototype of [gojira](https://github.com/tenishai/gojira)'s Kubernetes target. It deploys each agent kobo composes into a namespace named after the agent, and only kobo can reach it |
| [daedalus](https://github.com/tenishai/daedalus) | The runtime every agent runs on: the `daedalus-runtime` image, with the agent's bundle mounted in |
| [techne](https://github.com/tenishai/techne) | Each agent's memory, kept on the data volume |
| dex | Sign-in, when `ROOM_URL` is set |
| [Open WebUI](https://github.com/open-webui/open-webui) | [Chat](guide.md#chat), on port 8081, when `CHAT_URL` is set. It calls the room's models through a small proxy of its own, not through agentgateway, and reaches kobo's tools over MCP |
| ergon's setup page and `box-model` | The page that sets up [ergon](guide.md#ergon), and its developers' way to the room's first model. With Chat, unless `ERGON_SETUP=off`; an installed ergon keeps `box-model` |
| Traefik | Port 80 (or 443 with sign-in) to kobo and `/work`, port 8081 to Chat, and port 8089, which only pods reach, from ergon's setup page to sero |

## How an agent comes to life, and how it works

```mermaid
sequenceDiagram
    participant U as you (browser)
    participant K as kobo
    participant G as gojira-k8s
    participant A as agent (daedalus)
    participant C as cabal
    participant W as agentgateway
    participant M as your model
    U->>K: New agent: persona, name, group, model
    K->>K: write the bundle, key and grants (sero, bab)
    K->>G: deploy
    G->>A: namespace, pod, bundle mounted
    U->>K: the agent's Chat tab in kobo
    K->>C: task for the agent
    C->>A: A2A task, with a token minted for this hop
    A->>W: model and tool calls, with the agent's own key
    W->>M: forwarded, metered against the agent's limit
    A-->>C: reply
    C-->>K: reply shown in that tab
```

- **kobo is where agents are defined.** It writes each agent's bundle into the `/config` folder
  (`kobo/agents/<name>`), and gojira-k8s mounts it into the agent's pod.
- **An agent never holds your model key.** It holds a key of its own for agentgateway, which kobo
  can limit and which kobo's Usage page reports on.
- **Agents reach each other only through cabal**, which checks a token on every hop. Who may ask
  whom is kobo's colleague setting for each agent.

## What happens at boot

```mermaid
flowchart TD
  E["entrypoint.sh: render the manifests from the settings, link the baked images, start k3s"] --> J["bootstrap Job, named for this boot"]
  J --> A["rooms lane: 30 cabal, 45 agentgateway, 65 sign-in, 70 kobo (which runs 75 gojira-k8s), 80 Chat, 85 ergon's setup page"]
  J --> B["secrets lane: 50 sero, 55 sero OIDC"]
  J --> C["permissions lane: 60 bab"]
  A & B & C --> F["90: restart what an upgrade changed"]
  F --> H["healthy: this boot's Job completed"]
```

- **Every boot runs every install phase**, and each checks before it creates, so a box that is already
  installed only unseals OpenBao and moves on. A phase must never undo what someone changed or
  deleted (see [AGENTS.md](../AGENTS.md)).
- **The lanes run side by side.** The rooms lane waits on the other two at three points: phase 70
  needs bab's Secret from phase 60, and External Secrets from phase 55 before it makes `onigiri`;
  phase 85 needs sero's namespace, which phase 50 makes first thing, for a route of its own.
- **State that has to survive a reboot** (cabal's login token, its Fernet key, OpenBao's init file)
  is on the `bootstrap-state` volume claim.
- **Starting downloads nothing.** Every image the box runs was pulled during the build's seed boot and
  baked in. ergon's own image is the exception: it is downloaded when a person approves setting ergon up.

The log for all of this is the newest `config/logs/install-*.log`. Each phase is marked
`=== phase N`, and its lines start with `[N]`.

## Where to change what

| To change | Edit |
|---|---|
| A service's version | `env.sh`, `suite/Dockerfile` and `docs/building.md` together (`tests/check-versions.sh` checks) |
| A setting | `box/entrypoint.sh`, `compose.yaml`, `.env.example` and the table in `docs/guide.md` together |
| How a service is installed | its phase in `phases/` and its files in `overlays/` |
| What `bento-check` checks | `phases/99-verify.sh` |
| How agents are deployed | `gojira-k8s/` and `overlays/gojira-k8s/` |

## Planned

ergon's reviewers and developers are to join the room's cabal as kobo agents, so every agent in the
room can reach them, with kobo still the one place agents are defined. That isn't built: today ergon
runs beside the room with a cabal of its own, and a person reaches it through Chat, its Work page, and Claude Code.
