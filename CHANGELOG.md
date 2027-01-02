# Changelog

What changes for someone running bento. Images are tagged with the commit they were built from,
and a release's image with its version too.

## Unreleased

### Added

- **Claude Code can log in to ergon through the box's sign-in, with no secret,** as the public client `claude-code`, at `/work/setup/mcp` and `/work/mcp`. Other programs on your computer can skip the grant prompt while your browser is signed in, and use ergon as you: [read this first](docs/guide.md#log-claude-code-in-to-ergon). A box that already had ergon needs a plan approved after the upgrade (`update_ergon` will do, even at the same version) before ergon's own tools (`/work/mcp`) accept the login; the setup tools (`/work/setup/mcp`) need no plan, only the setup page on (`ERGON_SETUP` not off, and Chat). kobo's sign-in is unchanged.

### Fixed

- **A restart no longer imports the image tarballs again** (about 20 seconds saved). Images that had only a digest for a name now also carry a tag, so k3s's import succeeds, and the box records it, so an unchanged tarball is skipped at the next start. A new image has new tarballs, so an upgrade still imports.

## 0.3.0 (2026-12-31)

### Upgrading

- **cabal's database changes format at the first start.** The box copies every volume first, as it does for each new image, so
  there is a copy to go back to. 0.2.0 can't open the new format: the guide has [the steps for going
  back](docs/guide.md#go-back-from-030-to-020).

- **If you have ergon, update it after the box:** ask for it in Chat and approve the plan. ergon's own cabal changes format then too.
  Let running work finish first, because the update restarts ergon. If some time has passed since the box's upgrade,
  [back up](docs/guide.md#back-up-and-restore) again: the box made its copy then, not now.

- **ergon's reviewers cost more on Claude Code.** After the update, Prudence runs Claude Opus 5.6 at high effort, and Constance and
  Temperance run Sonnet 5.6. They find more and block more, and a review by all three goes from about $0.71 to $2.30 at list
  price, or uses that much more of your Claude plan. Reviewers on the box's own model keep that model.

### Added

- `bento-check` tests that an agent can call a tool: from its own pod, through agentgateway and bab, to a small test server
  that exists only while the check runs. It also tests that calls nobody allowed are refused. The test connection is removed
  afterwards; bab's history keeps a line for each run.

### Changed

- **ergon 0.6.0** (was 0.4.0). A developer with a question now says so and stops, instead of guessing. Prudence's reviews name the
  version of her instructions. ergon's plans for longer work (`ergon plan`) aren't part of a box yet.

- **cabal 0.10.0** (was 0.9.0). Tasks waiting for a busy or stopped agent no longer keep other agents' tasks from starting.

- The guide now says that a box on your own machine can't connect AWS or Google Cloud yet, and that a tool server
  needs an `https://` address with a public certificate. It said before that both clouds worked.

### Fixed

- In Chat, onigiri could keep saying it needed a model after you had given it one, for as long as you stayed in the same
  conversation. It now carries on as normal. A conversation where it has already said so in its own words can stay
  stuck: start a new chat.
- Turning Chat on for a box that was already installed with sign-in failed, and the box showed as unhealthy. kobo kept
  its old settings and refused Chat's connection. kobo now restarts when bento changes its settings.

## 0.2.0 (2026-12-25)

### Upgrading

- **If your box has `ROOM_URL` and no `ADMIN_PASSWORD`, set one before you upgrade.** Until you do, bento
  won't start, and `docker logs bento` says what to set. Your data stays as it is. Any browser already
  signed in with the old password stays signed in for up to 7 days.

- **A start can now stop where it used to carry on.** If Kubernetes refuses a change during the install, that step
  stops and its log says why. A box that has been hiding such a problem will say `FAILED` at the next start and
  show as unhealthy; what was running keeps running.

- **If you have ergon, update it after the box:** ask for it in Chat and approve the plan. ergon 0.3.0's login to its own
  cabal ends 30 days after ergon was installed, and the Work page and work tools stop then. Updating later still repairs it.

### Changed

- **A box opened to other machines needs a password of its own.** With `ROOM_URL` set, bento no longer has a
  default password, and it refuses the old one, `k0b0`. That account is an admin and can approve ergon's plans. A box with no
  `ROOM_URL` has no sign-in and doesn't change.

- **ergon 0.4.0** (was 0.3.0). If you have ergon, ask in Chat to update it after you upgrade the box. Its login to its own cabal no
  longer ends 30 days after it was installed, which stopped the Work page and the work tools.

- **kobo 0.3.138** (was 0.3.137). **Replace** is now on every connection that takes something typed, so a password or key
  can be entered again without removing the connection and losing the access given on it.

### Added

- `bento-check` tests that network rules are enforced on this machine. They are what keeps ergon's workers from
  reaching the internet except through its proxy.

### Fixed

- **An install step no longer carries on after Kubernetes refuses its change.** Most steps ignored it, so after an
  upgrade a service could go on running its old version while the install looked fine.
- OpenBao's key is checked on disk before the install goes on, and a full disk stops the install before the key is made.
- `bento-check` no longer fails "archivist chat" when the reply starts with a blank line, and it shows the error when there is one.
- onigiri waits for an agent that is restarting before it says the agent failed.
- On a new box, Chat no longer opens with Open WebUI's release notes, and with no sign-in it greets you by the name kobo has
  for you, `admin@home.lan`, not `admin@tenish.ai`. Chat on an existing box keeps the name and settings it has.
- pip in the images is 26.3.1, which fixes the known advisories in the one Python's image brings.
- **A missing or unreadable `/config` folder no longer deletes your agents and their memory.** bento
  removed every agent whose folder it couldn't find, checking twice a minute. It now removes one that way
  only when it has read that folder since it started, another agent's folder is still there, and three checks in a row agree.
  Deleting an agent in kobo works as before. If kobo says a delete failed, press Destroy again:
  bento no longer always cleans up after a failed one.
- **kobo keeps working after the computer sleeps for a day or more.** kobo's login to cabal lasted 24
  hours. If it ended during a sleep, kobo couldn't use cabal until the box was restarted. The login now lasts 30 days and is
  renewed about weekly. One that has ended is replaced within an hour of waking; that can restart cabal, which
  cuts off tasks running then. kobo also restarts about weekly now, not every 12 hours.
- On a new box, the job that renews that login no longer fails while the box is still installing.

## 0.1.0 (2026-12-24)

The first numbered version. Before it, images had only a commit for a tag. If you ran one of those, read Upgrading,
Changed and Fixed too.

### Added

- **Chat: make and run agents by talking.** Open WebUI 0.13.5 runs beside kobo, connected to kobo's
  tools and offering the room's models, with a **Chat** link in kobo's sidebar. You talk to onigiri:
  the room's first model, with instructions for helping people use the room. On a box with no model it
  says where to give it one. Common kinds of keys and tokens pasted in Chat are taken out before a
  model sees them; the guide lists them. Chat's suggested follow-ups and tags are off. With Compose it is on at http://127.0.0.1:8081, so Compose
  now publishes port 8081 of this machine as well as 8080. A box with sign-in needs `CHAT_LISTEN` and
  `CHAT_URL`; one sign-in then covers both, and logging out of kobo logs out of Chat. `CHAT_URL=`
  turns Chat off and takes away its access to the model keys. The guide has a new section, "Chat".
- **Install with Claude Code**, a new page: what to say to Claude, the steps it follows, and the parts
  you do yourself.
- **Set up ergon by asking for it in Chat.** ergon adds developers for a GitHub repo and reviewers for its
  pull requests. onigiri writes a plan; you approve it on a page of the box, and tokens are entered only
  there. ergon is downloaded then, not before. The guide has a new section, "ergon". `ERGON_SETUP=off`
  leaves it out.
- **A Work link in kobo's sidebar.** It opens the box's own `/work`: ergon's page, or its setup page until
  ergon is installed. `WORK_URL` points it somewhere else.
- The first start on a new image copies every volume aside (`bento-volume-copies` in the data
  volume, last two kept) before k3s starts, and stops if there isn't room. `BENTO_SKIP_VOLUME_COPY=1`
  skips it. The guide says how to put a volume back. (issue 26)
- **A `gvisor` RuntimeClass.** A pod that sets `runtimeClassName: gvisor` runs on gVisor's own
  kernel (release 20261222.0, baked in) instead of the host's, so code it runs doesn't reach the
  host kernel directly. It's for pods that run untrusted code, such as an agent's test runner;
  bento's own services stay on the default runtime. `bento-check` starts one such pod and checks
  its kernel.
- **Your own assistant can connect to the room.** kobo serves its MCP server in every
  box with nothing to set up: a box with no sign-in answers it on its own machine only
  (`claude mcp add --transport http kobo http://127.0.0.1:8080/mcp`), and a box with sign-in asks
  you to press Allow on a page of the room. The guide has a new section, "Connect your assistant".
- **The skills pages open at once, and Activity lists tool calls.** An agent's
  Skills tab and the admin Skills page open from what the room holds, and an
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
  the next start, its rules included. An `onigiri` wearing a persona bento didn't give it is left as it is, and so are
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
- **`gemini/` models are refused at start.** kobo doesn't take Gemini, so a Gemini box got no
  `onigiri` and no message saying why, and a build with one failed. The box now stops with a reason;
  reach Gemini models through OpenRouter (`openrouter/google/<model>`).
- **A build that ends without `onigiri` says what to do.** With a real model, the failure message
  says to fix the model settings or build with no `MODEL_ID`. With the stand-in, it says the cause is
  in bento, kobo or `box/stub-model.py`. Either way it says to ignore phase 70's "the next start
  tries again" in the log tail above it, which is advice for a running box. `docs/building.md` says
  a real model fails the build the same way.
- **Newer services:** cabal 0.9.0, techne 0.22.0, kobo 0.3.137, bab 0.4.56, daedalus 0.19.1, gojira 1.10.6
  and sero 0.1.6. ergon, new in the box, is 0.3.0. In kobo,
  each connection on an agent's Access tab offers Off or Full read, and Full read waits for a reviewer.
  Write access and any other permission are asked for through your assistant and reviewed, and a waiting
  request can be taken back. An agent with access to many services opens their tools on demand. gojira's
  pages and messages are in plainer words, and its apps list no longer runs it out of memory. A bab
  connection check can pass with a warning; bab's new Azure tools aren't offered here, because they need a
  Google identity a box doesn't have. daedalus puts the fixed part of an agent's prompt first, so a
  provider can cache it. kobo and cabal run their database migrations when they first start after an upgrade.
- The first install is at least 2 minutes faster: the secrets and permissions services
  now install beside kobo, not before it. The install log marks which phase each
  line came from.

### Fixed

- **On Linux, agents reach a model server that listens only on Docker's own address.** `host.docker.internal`
  meant one address to the box and another to what runs inside it, so such a server answered a check from the
  box while kobo's first page said nothing answered.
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
