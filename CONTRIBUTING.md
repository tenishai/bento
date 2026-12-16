# Contributing to bento

bento only installs and wires the suite. A change to how a service behaves belongs in that
service's repository; a change to versions, manifests, the boot steps or the image belongs here.

1. Branch, and commit with `git commit -s`. The sign-off certifies the
   [Developer Certificate of Origin](https://developercertificate.org/).
2. Build the image ([how](docs/building.md#build)), start it on a fresh volume, wait for
   `healthy`, and run `docker exec bento bento-check`.
3. Open a pull request and paste the check's table into it. CI runs only fast checks, listed in
   `.github/workflows/ci.yml`. It can't start the suite, so that table is the evidence that
   the change works.
4. If a user would notice the change, add a line to [CHANGELOG.md](CHANGELOG.md).

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

You may use AI tools. You're responsible for what you submit: read it, run it, and be able to
explain it.

Report security problems privately, as [SECURITY.md](SECURITY.md) describes.
