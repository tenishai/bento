"""cabal's model settings, applied on every boot so a new MODEL_ID, MODEL_BASE or key takes effect.

cabal's personas call the model through the litellm library inside cabal-core; there is no
LiteLLM proxy. [litellm] api_base is MODEL_BASE when one is set (a self-hosted server), the
key is read from the model-key Secret as MODEL_API_KEY, and every persona and subordinate
uses MODEL_ID, a litellm route such as openai/<served name> or anthropic/<model> (env.sh).

A config from before the proxy was dropped is migrated too: litellm.yaml leaves the
kustomization and the proxy's api_base is replaced. Prints "set-model: changed" when it
rewrote a file, so the caller restarts cabal-core to read it.
"""
import os, re, sys

d = sys.argv[1]
base, route = os.environ.get("MODEL_BASE", ""), os.environ["MODEL_ID"]
changed = []


def edit(name, fn):
    p = f"{d}/{name}"
    s = open(p).read()
    t = fn(s)
    if t != s:
        open(p, "w").write(t)
        changed.append(name)


def config(s):
    if s.count("    [litellm]\n") != 1:
        sys.exit("set-model: expected one [litellm] block in configmap.yaml")
    block = "    [litellm]\n" + (f'    api_base = "{base}"\n' if base else "") + '    api_key_env = "MODEL_API_KEY"\n'
    s = re.sub(r"^    \[litellm\]\n(?:    (?:api_base|api_key_env) = .*\n)*", lambda _: block, s, flags=re.M)
    out, section, personas = [], "", 0
    for line in s.splitlines(keepends=True):
        m = re.match(r"^    \[([a-z0-9_.]+)\]\n", line)
        if m:
            section = m.group(1)
        if re.match(r"^    model_override = ", line):
            continue  # re-added under each persona header below
        if re.fullmatch(r"personas\.[a-z0-9_]+\.subordinates\.[a-z0-9_]+", section):
            line = re.sub(r'^(\s+)model = "[^"]*"', lambda m: f'{m.group(1)}model = "{route}"', line)
        out.append(line)
        if m and re.fullmatch(r"personas\.[a-z0-9_]+", section):
            out.append(f'    model_override = "{route}"\n')
            personas += 1
    if personas < 5:
        sys.exit(f"set-model: found {personas} personas, expected at least 5")
    return "".join(out)


def deployment(s):
    if "name: MODEL_API_KEY" in s:
        return s
    anchor = "          env:\n"
    if s.count(anchor) != 1:
        sys.exit("set-model: cabal-core env anchor not found")
    return s.replace(anchor, anchor + "            - name: MODEL_API_KEY\n"
                     "              valueFrom: {secretKeyRef: {name: model-key, key: key}}\n", 1)


edit("configmap.yaml", config)
edit("cabal-core.yaml", deployment)
edit("kustomization.yaml", lambda s: s.replace("  - litellm.yaml\n", ""))
print(f"set-model: {'changed ' + ', '.join(changed) if changed else 'unchanged'} ({route}{' at ' + base if base else ''})")
