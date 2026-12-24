"""The /work routes (phase 85), as JSON for kubectl. argv: `sign-in` or `local`, and `setup` or
`ergon` (its setup page is off). ERGON_TOKEN is ergon's token, for `local`."""
import json
import os
import sys


def under(path: str) -> str:
    """The path itself or below it. A bare prefix would also take /workshop."""
    return f"(Path(`{path}`) || PathPrefix(`{path}/`))"


def route(match: str, priority: int, service: str, *middlewares: str) -> dict:
    out = {"kind": "Rule", "match": match, "priority": priority, "services": [{"name": service, "port": 8090}]}
    return {**out, "middlewares": [{"name": m} for m in middlewares]} if middlewares else out


def manifests(mode: str, pages: str, token: str) -> list[dict]:
    here = "" if mode == "sign-in" else "(Host(`127.0.0.1`) || Host(`localhost`)) && "

    def ingress(name: str, namespace: str, routes: list[dict]) -> dict:
        return {"apiVersion": "traefik.io/v1alpha1", "kind": "IngressRoute", "metadata": {"name": name, "namespace": namespace},
                "spec": {"entryPoints": ["web", "websecure"], "routes": routes}}

    setup = [ingress("ergon-setup", "ergon-setup", [
        route(here + under("/work/setup"), 200, "ergon-setup"),
        route(here + under("/work"), 50, "ergon-setup")])] if pages == "setup" else []
    work = [route(here + under("/work"), 100, "ergon-serve")]
    if mode == "sign-in":
        return [*setup, ingress("ergon-work", "ergon", work)]
    reader = {"apiVersion": "traefik.io/v1alpha1", "kind": "Middleware", "metadata": {"name": "ergon-reader", "namespace": "ergon"},
              "spec": {"headers": {"customRequestHeaders": {"Authorization": f"Bearer {token}"}}}}
    work.append(route(here + "Method(`GET`) && (Path(`/work`) || Path(`/work/api`))", 150, "ergon-serve", "ergon-reader"))
    return [*setup, reader, ingress("ergon-work", "ergon", work)]


if __name__ == "__main__":
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": manifests(*sys.argv[1:3], os.environ.get("ERGON_TOKEN", ""))}))
