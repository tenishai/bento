# bento user guide

[What happens on the first start](#what-happens-on-the-first-start) · [Settings](#settings) ·
[Sign-in and https](#sign-in-and-https) · [Make an agent](#make-an-agent) ·
[Connect your assistant](#connect-your-assistant) · [Chat](#chat) · [ergon](#ergon) ·
[Cloud tools](#cloud-tools) · [Tool servers](#tool-servers) · [Slack](#slack) ·
[Where your data is](#where-your-data-is) · [Upgrade](#upgrade) ·
[Back up and restore](#back-up-and-restore) · [Stop or remove it](#stop-or-remove-it) ·
[How fast it answers](#how-fast-it-answers) · [Troubleshooting](#troubleshooting)

## What happens on the first start

Without Docker Compose, this `docker run` does the same as `docker compose up -d`:

```sh
docker run -d --name bento --privileged --restart unless-stopped -p 127.0.0.1:8080:80 \
  -p 127.0.0.1:8081:8081 -e CHAT_URL=http://127.0.0.1:8081 \
  --add-host host.docker.internal:host-gateway \
  -v bento-data:/var/lib/rancher/k3s -v "$PWD/config:/config" \
  ghcr.io/tenishai/bento:latest
```

Neither needs any settings. The command returns once the 1.9 GB image is downloaded, and the
install carries on in the background. Until it finishes, `docker ps` shows `health: starting` and
the web page may not load. Docker Desktop and Podman are untested.

Measured on a 12-core server with 61 GB of memory. The same server limited to 2 processors and 4 GB
took about 6 minutes to install. At 100 Mbps, the download alone is over 2.5 minutes. The table is from an earlier
version: four test installs of 0.3.0 took 4 to 6 minutes, not counting the download.

| Step | In the install log | Time |
|---|---|---|
| Docker downloads and unpacks the image (1.9 GB) | | about 1 min |
| Kubernetes starts and loads the services' images | | about 40 s |
| Three groups of services install side by side: | | 2 to 2.5 min |
| · cabal (passes work between agents), agentgateway (the gateway to tools and models), sign-in if you set `ROOM_URL`, then kobo, the concierge `onigiri` if the settings name a model kobo takes, and, if you set `CHAT_URL`, [Chat](#chat) and [ergon's setup page](#ergon) | `phase 30`, `45`, `65`, `70`, `80`, `85` | 2 min |
| · sero and OpenBao, for secrets | `phase 50`, `55` | 1.5 to 2.5 min |
| · bab, for permissions | `phase 60` | 1 min |
| A restart of what still runs an old image, after an upgrade | `phase 90` | 1 s |

The log is the newest file in `config/logs/`. The groups write to it at the same time, so each
phase's start and end are marked `=== phase N`, and its own output starts with `[N]`. It ends with `bootstrap done`. Docker checks the box every 30
seconds, so `healthy` can show up to half a minute after that.

Every start runs the same steps, but skips what is already installed, so a restart takes 1 to 1.5
minutes and an upgrade about 2, plus the download. If the first start runs much longer than this,
see [troubleshooting](#troubleshooting).

## Settings

With Docker Compose, settings go in `.env`, and `docker compose up -d` applies a change. With
`docker run`, they are `-e NAME=value`; to change one, run `docker rm -f bento` and then your full
`docker run` command again with the same volume and folder. Either way your data stays, and the box
takes about 2 minutes to come back.

| Setting | Default | What it does |
|---|---|---|
| `MODEL_ID` | none | The model ([how to write it](#the-model)). Without it, kobo asks on its first page |
| `MODEL_BASE` | none | A self-hosted model server's address, ending in `/v1` |
| `MODEL_API_KEY` | none | The key for a hosted model, or for a server that wants one |
| `ROOM_URL` | none | The https address browsers use. Turns on sign-in and https |
| `ADMIN_EMAIL` | `admin@tenish.ai` | The sign-in name, with `ROOM_URL`. No mail is sent to it |
| `ADMIN_PASSWORD` | none | Its password. Needed with `ROOM_URL`: bento won't start without one of your own |
| `SLACK_URL` | none | The https address Slack reaches the box at ([Slack](#slack)) |
| `CHAT_URL` | none; with Compose `http://127.0.0.1:8081` | Chat's address as a browser reaches it. Turns [Chat](#chat) on |
| `WORK_URL` | the box's own `/work`, when the setup page is on or ergon is installed | Where the **Work** link in kobo's sidebar goes. Set it only for an [ergon](https://github.com/tenishai/ergon) that runs somewhere else |
| `ERGON_SETUP` | on, when Chat is on | `off` leaves out the page that [sets up ergon](#ergon) |
| `PUID`, `PGID` | `1000` | Who owns the files in the `/config` folder |
| `BENTO_SKIP_VOLUME_COPY` | none | `1`: start a new image without first copying the volumes ([Upgrade](#upgrade)). Remove it afterwards |
| `BENTO_LISTEN` | `127.0.0.1:8080:80` | The published port, as `-p` takes it. With `docker run`, give it as well as `-p` if the port isn't 8080 |
| `CHAT_LISTEN` | `127.0.0.1:8081:8081` | Compose only: Chat's published port |
| `BENTO_TAG` | `latest` | Compose only: the image tag |

A new `MODEL_ID` applies to cabal's personas. An agent keeps the model it was made with, and kobo
keeps the models it was given: change those in kobo under **Admin, Models**.

### The model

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

#### A model server on this machine

- From inside the box, this machine is `host.docker.internal`, not `localhost`.
- On Linux the box reaches this machine over Docker's own network, so the server has to listen
  there too and not only on `127.0.0.1`. For Ollama that is `OLLAMA_HOST=0.0.0.0`.

## Sign-in and https

Without `ROOM_URL`, anyone who can reach kobo controls it. To use bento from other machines, give
it the https address browsers will use and publish port 443 in place of 80. With Compose, in `.env`:

```sh
BENTO_LISTEN=192.168.1.20:8443:443
ROOM_URL=https://192.168.1.20:8443
ADMIN_PASSWORD='choose-your-own'
```

With `docker run`:

```sh
docker run -d --name bento --privileged --restart unless-stopped -p 192.168.1.20:8443:443 \
  -v bento-data:/var/lib/rancher/k3s -v "$PWD/config:/config" \
  -e ROOM_URL=https://192.168.1.20:8443 -e ADMIN_PASSWORD='choose-your-own' \
  -e MODEL_BASE=http://<host>:<port>/v1 -e MODEL_ID=<model name> ghcr.io/tenishai/bento:latest
```

- Sign in as `admin@tenish.ai`, or your `ADMIN_EMAIL`. That account is kobo's admin. (Without
  sign-in, whoever opens kobo is.)
- bento won't start until `ADMIN_PASSWORD` is set, and refuses `k0b0`, the old default. To change the
  password, change the setting and start the box again. A browser that is already signed in stays signed
  in for up to 7 days.
- The address must work from inside the container too: a LAN address or a DNS name, not
  `localhost`.
- The box makes its own certificate authority, so browsers warn until you trust it once. It is
  `config/ca.crt`; on macOS, open it and set "Always Trust".
- Don't publish port 80 as well. Plain http is for inside the box.
- To turn sign-in off again, remove `ROOM_URL` and publish port 80 in place of 443.

## Make an agent

The first time you open kobo it asks where your model is
([Give it a model](../README.md#give-it-a-model)). After that:

1. In kobo, press **New agent**, then **Build an agent**.
2. Pick a persona, type a name, choose a group and the model, and press **Create agent**.
3. A checklist shows the steps. When they are done, talk to it in its **Chat** tab.

**Getting started** in kobo's sidebar covers the rest. It is written for kobo on a company's
cluster, so some of what it describes isn't set up in bento.

cabal also has personas of its own, which you reach from a terminal:
`docker exec -it bento bento-cbl chat archivist`.

A box that started with a model in its settings, and kobo took it, has `onigiri`, the room's concierge. Ask it which
agent can help with something, or what is in the room, and it points you to the right one. It reads
the room's roster but doesn't call other agents for you (kobo's roster-only colleague mode), because
that call would run as onigiri rather than as you. An `onigiri` from before the concierge is switched
to it once, at the next start. Delete it whenever you like. It stays deleted.

## Connect your assistant

kobo serves an MCP server, so your own assistant can work in the room for you: list agents, make
one, talk to it, ask for access. The room's **Getting started** page shows the address and the
command under **Connect your assistant**.

**A box with no sign-in** answers its MCP server on the machine it runs on, and nowhere else (kobo
refuses requests addressed to any other host, even with `BENTO_LISTEN` on a LAN address). On
that machine, for a box on port 8080:

```sh
claude mcp add --scope user --transport http kobo http://127.0.0.1:8080/mcp
```

`--scope user` makes the server available from every folder; without it Claude Code ties it to the folder you added it in.

There is nothing to sign in to. The assistant acts as the box's one person. In any other
assistant, add a remote MCP server with that address.

**A box with sign-in** (`ROOM_URL`) serves it at `<ROOM_URL>/mcp`. Your assistant opens a page of
the room in your browser: sign in if it asks, check what is asking to connect, and press
**Allow**. The assistant then acts as you. In Claude Code, you start the sign-in yourself: run `/mcp`, choose **kobo**, then **Authenticate**. The box's certificate is its own, so the machine your
assistant runs on has to trust `config/ca.crt` first.

bento has no setting to turn the server off yet: kobo's config is rebuilt from the image at every
start, so an edit to it doesn't last.

## Chat

Chat is [Open WebUI](https://github.com/open-webui/open-webui) running beside kobo, for working with
your agents by talking: "make me an agent that reviews pull requests", "ask onigiri who can help
with this". You talk to **onigiri**, who knows the room and does the work with kobo's tools. The first
time, on a box with no model Chat can use, onigiri sends you to the room to give it one. kobo's
sidebar has a **Chat** link that opens it in a new tab. The link is there only when Chat is on.

**A box with no sign-in** started with Compose has Chat at http://127.0.0.1:8081. It answers on the
machine the box runs on, and nowhere else. If something else uses port 8081, set both `CHAT_LISTEN`
and `CHAT_URL` to another port. With `docker run`, add
`-p 127.0.0.1:8081:8081 -e CHAT_URL=http://127.0.0.1:8081`.

**A box with sign-in** (`ROOM_URL`) needs an address for Chat: the same host as `ROOM_URL`, https,
and a port of its own. Until you give it one, Chat is off. In `.env`:

```sh
CHAT_LISTEN=192.168.1.20:8444:8081
CHAT_URL=https://192.168.1.20:8444
```

You sign in once for both. The first time Chat uses a kobo tool it opens a page of the room: press
**Allow**, and what Chat does in kobo is recorded as done by you. Logging out of kobo logs you out
of Chat too. Logging out of Chat leaves you signed in to kobo.

- **Models.** Chat offers the models the room has, a model you add later included. Its calls go
  straight to the model's server, so an agent's spend limit and kobo's Usage page don't count them.
  Models on Bedrock and Vertex aren't offered. The model has to be able to call tools.
- **onigiri** in Chat uses the first model in that list, which is in name order, so adding a model can
  change the one it uses. Pick another name in Chat's model menu to talk to a model directly. The agent called `onigiri` in kobo is a separate one, and the two don't
  share what they remember.
- **Keys and tokens.** Don't paste them in Chat. If you do, bento takes out the common kinds before a
  model sees them: GitHub, GitLab, Anthropic, OpenAI, Slack and Google keys, private key blocks, AWS
  key ids, and an AWS secret key with its name beside it. Any other kind, or a key split in two, gets
  through. Chat's own history keeps what you typed either way, so revoke it.
- **Tools.** Chat starts with ten of kobo's tools, because all 49 are too much for a small model, and with
  [ergon's](#ergon) when its setup page is on or it is installed.
  Change the list in Chat under **Admin Settings**.
- **Suggested follow-ups and tags** are off, because each is one more call to the model after every
  answer. Turn them on in Chat under **Admin Settings**.
- **Files** you attach are given to the model whole; there is no search over documents, and web
  search is off until you set it up in Chat.
- **To turn Chat off**, set `CHAT_URL=` in `.env`. Its conversations stay in the `bento-data` volume.

## ergon

[ergon](https://github.com/tenishai/ergon) adds developers that write code on a GitHub repo, and three
reviewers that check pull requests. It's optional. The box carries only its setup page; ergon itself
is downloaded when you approve setting it up (about 550 MB, once).

Ask for it in Chat: "can we set up ergon?" or "I need a couple of developers". onigiri writes a plan and
gives you a link. **Nothing changes until you approve the plan on that page.** There you:

1. Pick the repo, if you didn't name one.
2. Pick what the developers run on: the room's first model, or Claude Code on your own login.
3. Paste a GitHub token for the reviewers and add the key the page shows to the repo, so the developers
   can push. The token goes to the box's secret store, never to Chat or a model. The
   reviewers post as the token's account. With your own account's token, the verdict on a pull request
   you open is a comment, because GitHub doesn't let an account approve its own. If you want real
   approvals, use a token from a second account that has access to the repo.
4. Press **Approve**. A box with no sign-in also asks for a one-time code, which proves it's you and not a
   web page open in the same browser. This prints the newest one, at the end of the line:

   ```bash
   docker exec bento kubectl -n ergon-setup logs deploy/ergon-setup | grep 'page is' | tail -1
   ```

Then give it work in Chat:

1. Ask, and say what you want done: "have a developer fix this: ...", with the issue's text pasted in. The
   developers have the repo's deploy key and no GitHub token, so they can't read a private repo's issues.
2. Ask "how is it going?" until the answer says the work is done and names the branch the developer pushed.
   If the developer has a question instead, the work isn't finished, even if there is a branch: answer in
   Chat, and ask for a developer to carry on from that branch with your answer.
3. Open the pull request from that branch yourself, then give Chat its number: "ask the reviewers to check
   pull request 3". They check it and post on it. Labelling it `ready-for-review` on GitHub does the same;
   a new repo doesn't have that label, so create it once, under **Issues**, **Labels**.

**To change what ergon runs on**, remove it and set it up again: ask for each in Chat. Leave "Also delete
ergon's data" unticked, and the deploy key already on the repo keeps working. The page asks for the GitHub
token again.

The **Work** link in kobo's sidebar shows what is in progress and what needs you. Until ergon is
installed it opens the setup page. On a box with no sign-in, both answer only on the machine the box runs
on, as long as its port is published on `127.0.0.1`, which is the default. To reach the box from other
machines, turn on [sign-in](#sign-in-and-https). Programs inside the box, your agents included, can open
both too. They can read what is there, but not propose a plan, which takes the setup page's own token, or
approve one, which takes the one-time code.

- **What the setup page can touch.** Only ergon's own two namespaces, `ergon` and `ergon-runners`. It
  can't change kobo, your agents or the rest of the box.
- **The model.** Developers on the room's model follow it: change the first model in kobo and they use
  the new one. Their calls aren't counted in kobo's Usage page. As in Chat, a model on Bedrock or Vertex
  doesn't work for them.
- **To update ergon** after you upgrade bento, approve one more plan. An installed ergon stays on its version
  until then. Ask in Chat to update ergon: that plan moves it to the box's version and rewrites the list of logins it accepts, even when the version is the same. Any other plan moves it to the
  version the new box brings too. The setup page says when the two differ. It needs the setup page, so not with
  `ERGON_SETUP=off`. The update restarts ergon and cuts off the tasks it is running, so let them finish first.
- **To leave it out**, set `ERGON_SETUP=off`. An ergon that is already installed keeps running, with its
  Work page and its tools in Chat. Only the setup page and its tools go. Without ergon, nothing
  of it is left running.

### Log Claude Code in to ergon

On a box with sign-in, Claude Code can use ergon through the box's sign-in (Dex), as its own client,
`claude-code`. The client is there whenever ergon or its setup page is on. It is a public client: it has no secret,
and the box keeps none for it. Claude Code signs in with PKCE.

**Before you turn ergon or its setup page on, know this: the claude-code client is added whenever either is on, whether or not you use Claude Code.** Claude Code shows a grant-access page when it logs in.
Other programs on your computer can skip that prompt, and while your browser is signed in to the box they can log
in as `claude-code` and use ergon as you, with no prompt and no notice.

There are two endpoints, with the same login. `<ROOM_URL>/work/setup/mcp` holds the tools that set ergon up:
`setup_status`, `propose_plan` and `plan_status`. `<ROOM_URL>/work/mcp` holds ergon's own tools, and exists once ergon is
installed. Claude Code can't find the login by itself: kobo answers the well-known OIDC addresses with its own web
page, not a discovery document, so each command names the metadata URL. Use the box's `ROOM_URL` for `<ROOM_URL>`.
The machine needs to trust `config/ca.crt`, as it does for kobo. Claude Code's `kobo` entry stays as it is.

First the setup endpoint, then restart Claude Code so it loads it, then sign in from inside Claude Code: run `/mcp`, choose **ergon-setup**, choose **Authenticate**, sign in, and press **Grant Access**.

```sh
claude mcp add-json --scope user ergon-setup '{"type":"http","url":"<ROOM_URL>/work/setup/mcp","oauth":{"clientId":"claude-code","authServerMetadataUrl":"<ROOM_URL>/dex/.well-known/openid-configuration"}}'
```

Then `setup_status`, `propose_plan` and `plan_status` work as on a box with no sign-in, and you approve the plan on the page it
links to. Once the plan is approved and finished, add ergon itself, log in to it, and restart Claude Code one more
time so it loads. Without that last restart the ergon tools don't show up, and it looks broken when it is not:

```sh
claude mcp add-json --scope user ergon '{"type":"http","url":"<ROOM_URL>/work/mcp","oauth":{"clientId":"claude-code","authServerMetadataUrl":"<ROOM_URL>/dex/.well-known/openid-configuration"}}'
```

```sh
claude mcp login ergon
```

**You have to log in again after the box restarts.** Claude Code's login to ergon does not survive a restart (kobo's login does), so until you sign in
again, Claude Code has a dead connection to it. Do that from inside Claude Code: run `/mcp`, choose **ergon-setup** (and **ergon** as well, if it is set up), then choose **Authenticate**. Running `claude mcp login` in a separate terminal does not reach the session that is already running.

**A box that already had ergon** needs a plan approved after you upgrade bento, before Claude Code
can use ergon's own tools at `<ROOM_URL>/work/mcp`, because ergon consults the list of logins it accepts there, and
the list lives in ergon's own settings, which only an approved plan rewrites. An `update_ergon` plan will do, even
when the ergon version is unchanged, since the version is irrelevant and what changes is the accepted-logins list; any approved plan other than one that removes ergon rewrites that list too. The
setup tools at `<ROOM_URL>/work/setup/mcp` need no plan approved, so once the setup page is on they work straight away. With `ERGON_SETUP=off`, or with no Chat, there are no setup tools and nowhere to approve a plan, so turn the setup page on first.

## Cloud tools

**A box on your own machine can't connect AWS or Google Cloud yet.** kobo still lists both under **Admin**,
**Integrations**, but the access service, bab, has to prove who it is to the cloud, and here it can't:

- **Google Cloud:** bab takes its identity from the metadata server that Google runs for its own machines. Anywhere
  else, kobo says "the permission service refused its gcp identity". The tools for a project's clusters use the same
  connection, so they don't work either.
- **AWS:** bab signs in with a token from the box's own Kubernetes, and AWS has to fetch that Kubernetes' public keys.
  Their address, `kubernetes.default.svc.cluster.local`, works only inside the box, so AWS can't reach it.

There is no setting for a key file. [Issue 67](https://github.com/tenishai/bento/issues/67) tracks this.

The tools themselves are on (`BAB_TOOLS` in `overlays/bab/bab.yaml`). No agent is offered a cloud tool until an
account is connected.

## Tool servers

An admin can connect an MCP server in kobo under **Admin**, **Integrations**, then give an agent a permission on
it. The server's address has to start with `https://`, and its certificate has to come from a public authority such
as Let's Encrypt. That holds for a server on this same machine too: `http://host.docker.internal:<port>` is refused,
and a self-signed certificate fails, even one the box itself made.

The box adds the connection's token to every call it sends. If your server passes a caller's token on to something else, turn
that off. `kubernetes-mcp-server` does so by default, and its calls to the cluster then fail with a 401. Set
`cluster_auth_mode = "kubeconfig"` in its config.

## Slack

An agent can live in your Slack workspace: you mention it in a channel and it answers in the
thread. There are two ways to set that up, and the difference is whether Slack can reach the box.

**With an address Slack can reach**, kobo makes each agent's Slack app in one press.

1. Give the box a public https address that leads to its port. Any tunnel does, as long as the
   request still names the public address when it arrives. With Tailscale Funnel on the machine
   bento runs on, for a box on port 8080:

   ```sh
   tailscale funnel --bg --set-path /slack http://127.0.0.1:8080/slack
   ```

   The address is then `https://<machine>.<your tailnet>.ts.net`. Use one that stays the same:
   each agent's Slack app is made with it.
2. Put it in `.env` as `SLACK_URL=https://<that address>` and run `docker compose up -d` (with
   `docker run`, `-e SLACK_URL=...`).
3. At <https://api.slack.com/apps>, under **Your App Configuration Tokens**, generate a token
   for your workspace. In kobo, open **Admin**, **Integrations**, **Slack**, and paste the access
   token and the refresh token. kobo renews them from then on. A pair works in one kobo only.
4. On an agent's **Access** tab, on the **Slack** row, press **Create Slack app**, then approve
   it in Slack. You come back to the agent's page, and the agent restarts, usually in under a
   minute.
5. In Slack, invite the agent to a channel (`/invite @<agent>`) and mention it.

On that address the box answers only the two paths Slack calls: the one events arrive on and the
one an install returns to. Everything else asked of it is refused, so kobo's pages stay on your
machine even if the tunnel carries the whole address. The exception is a box you browse at that
same address (`ROOM_URL`), which has sign-in.

**Without one**, leave `SLACK_URL` out. The agent's **Slack** tab then walks you through making
the app at Slack yourself and pasting three values back; that app connects out from the box, so
nothing has to reach it. Step 3 above is needed either way.

## Where your data is

Everything the services save is on the host, in two places, and survives restarts, upgrades and
`docker compose down`.

| What | Where |
|---|---|
| kobo's database and catalogs, and each agent's files | The `/config` folder: `kobo/`, with agents in `kobo/agents/<name>` |
| Install logs (the last ten) and the CA certificate | The `/config` folder: `logs/`, `ca.crt` |
| Each agent's memory | The `bento-data` volume |
| cabal's data, sero's secrets (OpenBao), bab's database (Postgres), the gateway's record of model calls | The `bento-data` volume |
| Chat's conversations and settings | The `bento-data` volume |
| k3s itself, and its unpacked copy of the images | The `bento-data` volume |

- **The `/config` folder** is `./config` with Compose, or the folder you mount with
  `-v <folder>:/config`. Its files are ordinary files that belong to you (`PUID`, `PGID`).
- **The `bento-data` volume** is managed by Docker. Change what's in it through kobo or the
  services, not by editing its files.
- **Changes made inside the containers are lost.** The services' code and settings come from the
  image and your settings, and are put back on the next start or upgrade.

If you leave out the `/config` folder, kobo's data is in the volume too. Add the folder later and
the box copies it over on the next start. From then on keep the folder: the copy left in the
volume is no longer updated. A folder you add under `kobo/agents/` by hand isn't deployed.

## Upgrade

Your agents and their memories stay. [Back up](#back-up-and-restore) first.

```sh
docker compose pull && docker compose up -d
```

With `docker run`: `docker pull ghcr.io/tenishai/bento:latest`, `docker rm -f bento`, then your
`docker run` command again with the same volume and folder.

A box with `ROOM_URL` and no `ADMIN_PASSWORD` won't start on a version after 0.1.0: set one in `.env` first.

If the box has ergon, [update it](#ergon) afterwards: it stays on its version until you do.

`latest` is the newest build. A version tag such as `v0.3.0` is a release, and any other tag is the
commit it was built from. Set `BENTO_TAG` to stay on one.
An older image can't always read newer data: [from 0.3.0 to 0.2.0](#go-back-from-030-to-020) takes a few steps, and
other versions are untested.

The first start on a new image copies every volume (agents' memories, cabal, sero, bab's
database) into the `bento-data` volume, at `bento-volume-copies/<date>-<old version>`, before
anything runs. The last two copies are kept. It's a safety net, not a backup: it's in the same
volume. If there isn't room for it plus 1 GB, or the copy fails, the box stops and says so. Free
some space (deleting an older folder in `bento-volume-copies` counts), or set
`BENTO_SKIP_VOLUME_COPY=1` for that one start and remove it afterwards: while it's set, every
upgrade skips the copy. The copies keep whatever a volume held at the time, including data you
later delete or keys you later rotate, until two newer copies have replaced them.

To put one volume back, stop the box and replace the current folder's contents with the copy's.
Folders are named
`pvc-<id>_<namespace>_<name>`; a volume that was deleted and made again has a new `<id>`, so match
on the namespace and name:

```sh
docker compose stop
docker run --rm -v bento-data:/d alpine sh -c 'ls /d/bento-volume-copies/*/ && ls /d/storage'
docker run --rm -v bento-data:/d alpine sh -c \
  'find /d/storage/<current folder> -mindepth 1 -delete &&
   cp -a /d/bento-volume-copies/<copy>/<old folder>/. /d/storage/<current folder>/'
docker compose start
```

### Go back from 0.3.0 to 0.2.0

0.2.0's cabal can't open the database 0.3.0 made, so cabal's two volumes have to go back too. cabal then holds
what it held before the upgrade; everything else stays as it is now. The order matters: volumes put back before
0.2.0 has started once are changed again. Check first that the copy from your upgrade is still there, and don't switch
back to 0.3.0 partway: only the last two copies are kept, and each change of version makes one.

1. Set `BENTO_TAG=v0.2.0` in `.env` and run `docker compose up -d`. With `docker run`: `docker rm -f bento`, then your
   command with that tag.
2. Wait until this shows `Can't locate revision`, which can take five minutes. 0.2.0's cabal is then in place:

   ```sh
   docker exec bento kubectl -n cabal logs deploy/cabal-core -c cabal-core --tail 5
   ```
3. Put back `cabal_cabal-data` and `cabal_cabal-litestream-replica` with the commands above, both from the copy
   dated when you upgraded to 0.3.0, not the newer one that step 1 made. With `docker run`, use `docker stop bento`
   and `docker start bento` around them.

If ergon is on 0.6.0, whether you updated it or first installed it on 0.3.0, it stays there and keeps working. Chat
and the setup page will offer to move it to the version 0.2.0 brings: don't approve that, or any other plan for ergon
on the setup page, because the older ergon can't open its database.

## Back up and restore

Stop the box, copy the volume and the folder, start it again. The services' images are left out of
the copy, because the box unpacks them again:

```sh
docker compose stop
docker run --rm -v bento-data:/b/data -v "$PWD/config:/b/config" -v "$PWD:/out" alpine \
  tar -czf /out/bento-backup.tgz -C /b --exclude=data/agent/containerd --exclude=data/bento-volume-copies data config
docker compose start
```

**Treat the file as a secret.** It holds your model key and the key that opens sero's secrets.

To restore, put `compose.yaml`, `.env` and the backup in one folder on a machine where the
`bento-data` volume doesn't exist yet:

```sh
docker compose create
docker run --rm -v bento-data:/b/data -v "$PWD/config:/b/config" -v "$PWD:/out" alpine \
  tar -xzf /out/bento-backup.tgz -C /b
docker compose up -d
```

With `docker run`, use `docker stop bento` and `docker start bento` around the same copy.

## Stop or remove it

`docker compose stop` stops it and `docker compose start` brings it back. `docker compose down` also
removes the container and keeps your data. Restart the box at least every three
months. Its Kubernetes certificates expire after a year, and only a restart renews them.

To delete everything, your agents included:

```sh
docker compose down -v
sudo rm -rf config
```

With `docker run`: `docker rm -f -v bento && docker volume rm bento-data`, then the folder.

## How fast it answers

Almost all of the wait is your model. Each message carries about 2,800 tokens of instructions
before your own words, and a model that thinks first takes longer. On a home server that reads
about 300 tokens a second and writes 15, a short reply takes 10 to 30 seconds. A model server that
handles one request at a time makes agents wait for each other.

## Troubleshooting

Start with `docker exec bento bento-check`, which tests each service and has an agent answer, and the
install log: the newest file in `config/logs/`. When the settings name a model, the check also asks
cabal's own helper, the archivist.

- **It exits or keeps restarting.** Read `docker logs bento`. A missing model setting or `ADMIN_PASSWORD` is named there.
- **It never turns healthy.** Look in the install log for `FAILED`: it names the phase, and the lines
  starting with that number, such as `[50]`, say why. The box retries 3 times. `model: ... needs ...` means the model settings can't work as given: a hosted
  model without `MODEL_API_KEY`, or a self-hosted one without `MODEL_BASE`.
- **It's healthy but chat fails.** The install doesn't call the model, so a wrong model setting
  shows up only here. Check that `MODEL_BASE` isn't `localhost`, that the model server listens on
  the network, and that the key is right:
  `docker exec bento sh -c 'kubectl -n cabal logs deploy/cabal-core | grep -iE "auth|401|key"'`.
- **kobo shows `onigiri` as failed.** Open it to see which step failed, and fix the cause. If the box
  never turned healthy, the next start deletes `onigiri` and makes it again by itself; if that fails
  too, destroy `onigiri` in kobo and restart the box. If the box is healthy, it won't be remade:
  destroy it and make an agent of your own.
- **`bento-check` fails "network rules are enforced".** If it says a pod that may reach nothing still reaches
  something, this machine isn't applying Kubernetes network rules, so ergon's developers and reviewers could reach
  the internet without going through its proxy. Don't run ergon there until the check passes. If it says it
  can't tell, run it again.
- **`bento-check` fails a line that starts with "tools:".** If "an agent calls one" says the test pod did not
  start, the check couldn't run: fix the reason it names and run it again. Otherwise the test call failed, so look at the
  "bab" and "the room's gateway" lines. "the room's gateway" means the gateway your agents use didn't take an agent's
  token, or didn't refuse a call without one. If "other calls are refused" names a call that got through, disconnect
  your tool servers and [report it privately](../SECURITY.md).
- **An image is missing after you deleted it, and a restart doesn't bring it back.** A restart no longer re-imports a
  tarball whose size and modification time are unchanged, so a deleted image stays deleted. Delete
  `/var/lib/rancher/k3s/agent/images/.cache.json` and restart the box.
- **kobo says it couldn't delete an agent.** Press **Destroy** again.
- **Tasks were cut off after the machine woke up.** After a long sleep the box may have to restart cabal to renew its login,
  which ends the tasks running then. Give them again.
- **A new agent says "The room did not answer".** kobo can call an agent ready a few seconds before it has finished
  starting. Wait about 15 seconds and ask again.
- **The browser warns about the certificate.** [Trust the box's CA](#sign-in-and-https).

Found a bug? [Open an issue](https://github.com/tenishai/bento/issues) with the `bento-check` table.
Report security problems [privately](../SECURITY.md).
