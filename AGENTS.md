# AGENTS.md: bento

Instructions for AI coding agents working in this repo. Claude Code loads this through
`CLAUDE.md`; other tools read it directly.

Asked to install or use bento, not to change it? Follow
[docs/install-with-claude-code.md](docs/install-with-claude-code.md) and skip the rest of this page.

bento installs and wires the tenish suite inside one k3s container. Read
[docs/building.md](docs/building.md) first: what each folder holds, how the image is made, and what
happens at boot.

- **Phases run on every boot.** Each must do nothing when its work is already done, and must not
  undo what a user changed or deleted.
- **Data outlives the image.** A change has to work on a volume an older image made. Test an
  upgrade as well as a fresh install.
- **Starting downloads nothing.** A new image has to be pulled during the seed boot so that
  `box/build.sh` bakes it in. The one exception is ergon's own image, downloaded when a person
  approves setting ergon up.
- **Versions live in three places** (`env.sh`, `suite/Dockerfile`, `docs/building.md`);
  `tests/check-versions.sh` fails when they differ.
- **Settings live in four**: `box/entrypoint.sh`, `compose.yaml`, `.env.example` and the table in
  `docs/guide.md`. Change them together.
- **This repo is public.** No real host names, addresses, keys or home paths. Use
  `192.168.1.x` or `example.com` in examples.

CI checks only what needs no model. The evidence that a change works is the `bento-check` table from a
box built with it ([CONTRIBUTING.md](CONTRIBUTING.md)).
