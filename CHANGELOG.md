# Changelog

What changes for someone running bento. Images are tagged with the commit they were built from,
and a release's image with its version too.

## Unreleased

### Added

- **In Chat you talk to onigiri.** It is the default in Chat's model menu: the room's first model, with
  instructions for helping people use the room. On a box with no model it says where to give it one.
  Common kinds of keys and tokens pasted in Chat are taken out before a model sees them; the guide
  lists them. Chat's suggested follow-ups and tags are off.
- **Install with Claude Code**, a new page: what to say to Claude, the steps it follows, and the parts
  you do yourself.
- **Set up ergon by asking for it in Chat.** ergon adds developers for a GitHub repo and reviewers for its
  pull requests. onigiri writes a plan; you approve it on a page of the box, and tokens are entered only
  there. ergon is downloaded then, not before. The guide has a new section, "ergon". `ERGON_SETUP=off`
  leaves it out.
- **A Work link in kobo's sidebar.** It opens the box's own `/work`: ergon's page, or its setup page until
  ergon is installed. `WORK_URL` points it somewhere else.
- **Chat: make and run agents by talking.** Open WebUI 0.13.5 runs beside kobo, connected to kobo's
  tools and offering the room's models, with a **Chat** link in kobo's sidebar. With Compose it is on
  at http://127.0.0.1:8081. A box with sign-in needs `CHAT_LISTEN` and `CHAT_URL`; one sign-in then
  covers both, and logging out of kobo logs out of Chat. `CHAT_URL=` turns it off. The guide has a
  new section, "Chat". Compose now publishes port 8081 of this machine as well as 8080.
- The first start on a new image copies every volume aside (`bento-volume-copies` in the data
  volume, last two kept) before k3s starts, and stops if there isn't room. `BENTO_SKIP_VOLUME_COPY=1`
  skips it. The guide says how to put a volume back. (issue 26)
- **A `gvisor` RuntimeClass.** A pod that sets `runtimeClassName: gvisor` runs on gVisor's own
  kernel (release 20261222.0, baked in) instead of the host's, so code it runs doesn't reach the
  host kernel directly. It's for pods that run untrusted code, such as an agent's test runner;
  bento's own services stay on the default runtime. `bento-check` starts one such pod and checks
  its kernel. The image grows by about 190 MB.
- **Your own assistant can connect to the room.** kobo 0.3.120 serves its MCP server in every
  box with nothing to set up: a box with no sign-in answers it on its own machine only
  (`claude mcp add --transport http kobo http://127.0.0.1:8080/mcp`), and a box with sign-in asks
  you to press Allow on a page of the room. The guide has a new section, "Connect your assistant".
- **The skills pages open at once, and Activity lists tool calls.** With kobo 0.3.120 an agent's
  Skills tab and the admin Skills page open from what the room holds, and with bab 0.4.45 an
  agent's Activity tab lists the calls it makes through the gateway and how each ended.
- **Cloud tools come from the access service.** bab can serve the tools for AWS, Google Cloud and
  the workloads in a Google Cloud project's clusters itself, and the box turns all three on
  (`BAB_TOOLS=aws,gcp,k8s`). Once an account or a project is connected under **Admin**,
  **Integrations**, kobo puts that cloud's tools on the box's gateway, and an agent with a
  permission on the connection reaches them on a short-lived session of its own. Until a connection
  of that cloud exists, nothing is added to the gateway and nothing is offered to an agent.
- **`onigiri` is the room's concierge.** It wears a new Concierge persona, in every room's catalog,
  and kobo's roster-only colleague mode: it knows which agents are in the room and points people to
  them, and it doesn't call them on anyone's behalf. An `onigiri` from before is switched once, at
  the next start, its rules included (kobo 0.3.108 can edit a folder agent's persona, guardrails and
  colleague mode). An `onigiri` wearing a persona bento didn't give it is left as it is, and so are
  later changes made in kobo.
- **bento starts with no settings.** `docker compose up -d` with no `.env` brings the box up, and kobo's
  first page asks where your model is: an API key from Anthropic or OpenAI, or a model you run
  yourself. It finds Ollama and LM Studio on the machine by itself (the box can now reach the
  machine it runs on as `host.docker.internal`). A model in the settings still works and answers
  that page for you; only then, and only if kobo takes that model, is the sample agent `onigiri`
  made.
- **agentgateway is your agents' gateway to tools and models**, set up by kobo. Each agent has its own
  key for models, with a monthly spend limit you set in kobo, and kobo's Usage page shows what each
  one used. An MCP server you connect in kobo is reached through it, and an agent can use a tool only
  after you grant it.
- **Without sign-in, the person at the machine is kobo's admin.** The admin panel is there from the
  first start: Integrations, Models, Skills, People, Usage.
- **Each agent runs in a namespace of its own**, and destroying an agent in kobo removes everything
  that ran it. An agent can't be named after a namespace the box already has (`sero`, `bab`, `kobo`,
  `demo` and the like): its deploy is refused. Only kobo can reach gojira-k8s at all: deploy,
  destroy and its health check.
- Agents' secrets (the pass that lets agents talk to each other, each agent's model key) go through
  sero, and access goes through bab, as in a full install.
- The image grows by about 40 MB for agentgateway.
- **Slack.** `SLACK_URL` is the https address Slack reaches the box at. With it, kobo makes an
  agent's Slack app in one press, and on that address the box answers only the two paths Slack
  calls. Without it, the agent's Slack tab takes an app you make at Slack yourself, which needs no
  address. Before, the one-press button was always shown and could not work in a box with no
  sign-in. The [guide](docs/guide.md#slack) has the steps.
- Docker Compose: `compose.yaml` and `.env.example`.
- [How bento fits together](docs/architecture.md): what each service in the box does, how an
  agent's work moves between them, what happens at boot, and where to change what.
- A [user guide](docs/guide.md): what the first start does and how long it takes,
  settings, sign-in, where data is kept, upgrades, backups and troubleshooting. How the image is
  built moved to [docs/building.md](docs/building.md).
- The licences of the software in the image, in [NOTICE](NOTICE).
- The image is published for amd64 and arm64 (Apple silicon, arm64 servers), and Docker pulls the
  right one. It can also be built on an arm64 machine.

### Upgrading

- A box made by an older image keeps its agents and their memories. On the first start each one moves
  into a namespace of its own, taking its memory volume with it, and restarts once. Chat to them
  works again about a minute after the box turns healthy, when kobo has told cabal where they now
  are.
- Agents made before the upgrade keep calling the model the way they did. The model you set in the
  settings is connected in kobo for you, and new agents use it through the gateway. kobo's Models
  page also lists the old entry as not available; it can stay.
- Agents made before bento tagged its runtime with a version still name `daedalus-runtime:bento`,
  so kobo reads no version and keeps long-task trimming, memory in conversation and ask.person
  off for them ([issue 8](https://github.com/tenishai/bento/issues/8)). On each start, every
  ready agent that follows the room and still has the old name is moved to the room's version
  tag, which restarts it (after the move into its own namespace, on a box that needs both). One
  that holds a runtime of its own is left on it; one that isn't ready is moved on a later start.

### Changed

- **liminal is gone from the box.** Only cabal's librarian used it, to fetch web pages and keep notes,
  and the only calls we found on a running box were `bento-check`'s own. The librarian still answers,
  without those two tools. Your agents' tools are not affected: they come through agentgateway. The
  first start on this image cancels liminal's cabal token, then removes liminal, its data and its
  namespace. If cabal can't cancel the token, liminal stays and the next start tries again.
- daedalus 0.18.0 (from 0.16.1). It carries the pi engine and an allowlisted environment for the
  claude-code and pi engines (0.17.0), and on the litellm engine a system prompt whose fixed part
  comes first, with three prompt-cache markers per request (0.18.0). No bundle or config change;
  litellm stays at 1.104.2.
- **`gemini/` models are refused at start.** kobo doesn't take Gemini, so a Gemini box got no
  `onigiri` and no message saying why, and a build with one failed. The box now stops with a reason;
  reach Gemini models through OpenRouter (`openrouter/google/<model>`).
- **A build that ends without `onigiri` says what to do.** With a real model, the failure message
  says to fix the model settings or build with no `MODEL_ID`. With the stand-in, it says the cause is
  in bento, kobo or `box/stub-model.py`. Either way it says to ignore phase 70's "the next start
  tries again" in the log tail above it, which is advice for a running box. `docs/building.md` says
  a real model fails the build the same way.
- kobo 0.3.137, bab 0.4.56, daedalus 0.19.1, gojira 1.10.6 and sero 0.1.6 (from 0.3.120, 0.4.45,
  0.18.0, 1.10.3 and 0.1.5). kobo now checks agent bundles against daedalus 0.19.1's schema, so
  the runtime moves with it. In kobo: each connection on an agent's Access tab offers Off or Full
  read, and Full read waits for a reviewer; write access and any other permission are asked for
  through your assistant and reviewed; a waiting request can be taken back; an agent with access
  to many services opens their tools on demand; and a folder agent's runtime can be moved without
  the database locking.
  `BAB_TOOLS` stays `aws,gcp,k8s`: bab's new Azure toolset reads through bab's own Google
  identity, which a box doesn't have. kobo runs its database migrations when it starts after an
  upgrade.
- bab 0.4.45 and kobo 0.3.120 (from 0.4.37 and 0.3.111): the versions that carry the assistant
  connection, the skills pages and Activity, and the cloud tools above. kobo runs its database
  migrations when it starts after an upgrade.
- bab 0.4.37, kobo 0.3.111 and daedalus 0.16.1 (from 0.4.36, 0.3.107 and 0.15.0): the versions that
  carry the rest of Added above. kobo runs its database migrations when it starts after an
  upgrade.
- bab 0.4.36, kobo 0.3.107 and gojira 1.10.3 (from 0.4.35, 0.3.105 and 1.9.0). kobo runs one
  database migration when it starts after an upgrade. kobo reads the runtime's version from the
  image tag to turn on its trimming of long tasks; bento tags the runtime with its version (see
  Upgrading for agents made before that). gojira's pages and
  messages are in plainer words and its apps list no longer runs it out of memory. A bab
  connection check can pass with a warning.
- The first install takes about 3 minutes instead of 5 to 6: the secrets and permissions services
  now install beside kobo, not before it. The install log marks which phase each
  line came from.

### Fixed

- **An upgrade restarts everything that still runs an old image.** The last phase does that, but it
  crashed when the box still held an image whose tag had moved on, and the start was marked done
  anyway. It handles such an image now, and a failure there stops the install.
- **sero restarts when its settings change.** After an upgrade it kept running with the old ones.
- **An upgrade no longer fails when Docker gives the box a new address.** The network rules for sero
  and its OpenBao name the API server by address, and kept the old one, so OpenBao could not start
  and the install stopped at phase 55. Each start now corrects that address first, in sero's
  namespace and in ergon's two.
- A `#` or an odd character in `ROOM_URL`, `CHAT_URL`, `SLACK_URL`, `ADMIN_EMAIL`, `MODEL_BASE`,
  `MODEL_ID`, `PUID` or `PGID` no longer stops the box from starting with only a `sed` error. A bad `ROOM_URL` stops
  the install with a line that says what it must look like, a bad `CHAT_URL` turns Chat off, and a
  bad `SLACK_URL` is ignored; each says so in the install log.
- **A box whose External Secrets never comes up says so.** Phase 70 used to give up waiting after
  300 s without a word and fail later, at `onigiri`'s rollout. It now stops there with the webhook's
  last error (issue 15).
- The build's stand-in model answers 400 to a body that is JSON but not an object, instead of
  dropping the connection with only a Python traceback in the build log and no request line
  (issue 21).
- A first start with a model in the settings could fail for good: `onigiri` was made while
  External Secrets was still installing, kobo couldn't hand it its Secret, and every later start
  waited on an agent that could never come up. bento now waits for External Secrets before making
  `onigiri`, and makes again an `onigiri` that kobo couldn't finish and that never ran.
- After an upgrade, the box reported healthy while services that had just been restarted, kobo
  among them, were still coming up. It now waits for them.
- Removing `ROOM_URL` from a box that had sign-in left it starting forever. It now turns sign-in
  off.
- `bento-check` passed the archivist when its answer was empty, which is what a failed model call
  looks like. It now fails.
- A box that had been off for more than a day started with an expired cabal token in kobo. kobo now
  gets the current one on every start.
- A first install with a `/config` folder and no sign-in lost 5 minutes: kobo's volume was created
  before its namespace, so kobo could not start until the install's second try.
- The image's labels described k3s. They now describe bento.
