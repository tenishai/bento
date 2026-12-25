# Security policy

## Reporting a vulnerability

Please don't open a public issue for a security problem. Report it privately to
**security@tenish.ai**, or with the **Report a vulnerability** button if this repository's
**Security** tab shows one.

Say what the problem is, what an attacker could do with it, the image tag or commit you
tested, and how to reproduce it. A clear description is enough to start.

We acknowledge reports within 14 days, fix confirmed problems in the next image, and credit
you unless you'd rather we didn't. Only the latest image gets fixes.

A problem in one of the services (cabal, sero, bab, kobo, daedalus, techne, gojira, ergon)
belongs in that project's own repository. Send it to the same address if you're not sure.

## Known limits

bento is for trying the suite on a machine and network you trust.

- The container runs `--privileged`, so root inside it is effectively root on the host. A pod that
  escapes its container on the default runtime (runc) gets that root. Pods that run untrusted code
  can ask for `runtimeClassName: gvisor`, which puts gVisor's own kernel between them and the host's;
  bento's own services don't use it. gVisor's kernel itself runs inside the privileged container.
- Without `ROOM_URL`, kobo has no sign-in: anyone who can reach the published port is an admin.
- With `ROOM_URL`, the box has one account, an admin, and anyone who can reach the address can try its
  password. bento won't start on the default one (`k0b0`) unless the address is `localhost` or `127.0.0.1`.
- With `SLACK_URL`, the box tells that address apart by the name a request asks for. A tunnel that
  rewrites that name to a local one hands the caller the whole of kobo: carry only `/slack` through
  it, or keep the name.
- sero trusts an `x-forwarded-email` header. It isn't published outside the container, and
  its NetworkPolicy refuses ordinary pods, but anything with admin rights in the cluster can reach it.
- OpenBao's unseal key and root token are kept in the data volume beside the data they protect.
- The Kubernetes API server answers anonymous requests for its token issuer's discovery
  document, which OpenBao reads.
