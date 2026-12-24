# After an upgrade, pods started before k3s finished importing the new images still run the
# old ones under the same tag. Restart every workload with a container whose running digest
# is not the one its tag now names on the node.
. /root/kit/env.sh; set -euo pipefail
kubectl get nodes -o json > /tmp/node.json
kubectl get pods -A -o json > /tmp/pods.json
python - <<'P' | sort -u > /tmp/moved
import json
tag = {}   # tag -> digest refs on the node
for img in json.load(open("/tmp/node.json"))["items"][0]["status"].get("images", []):
    names = img.get("names") or []   # null for an old image whose tag moved on
    digests = {n.split("@", 1)[1] for n in names if "@" in n}
    for n in names:
        if "@" not in n:
            tag[n] = digests
for p in json.load(open("/tmp/pods.json"))["items"]:
    if p["metadata"].get("deletionTimestamp"):
        continue   # already going; its workload may be gone too
    own = (p["metadata"].get("ownerReferences") or [{}])[0]
    kind, name = own.get("kind"), own.get("name", "")
    if kind == "ReplicaSet":
        kind, name = "deployment", name.rsplit("-", 1)[0]
    elif kind == "StatefulSet":
        kind = "statefulset"
    else:
        continue   # Jobs and bare pods are left alone
    for c in p["status"].get("containerStatuses") or []:
        img, run = c.get("image", ""), c.get("imageID", "").split("@")[-1]
        if not img.startswith("docker.io/"):
            img = "docker.io/" + ("library/" + img if "/" not in img.split(":")[0] else img)
        if img in tag and run and run not in tag[img]:
            print(p["metadata"]["namespace"], kind, name)
P
while read -r ns kind name; do
  echo "restart $ns $kind/$name (image moved)"; kubectl -n "$ns" rollout restart "$kind/$name" >/dev/null
done < /tmp/moved
# The box turns healthy when this Job ends, so wait until they are back.
while read -r ns kind name; do kubectl -n "$ns" rollout status "$kind/$name" --timeout=300s; done < /tmp/moved
rm -f /tmp/node.json /tmp/pods.json /tmp/moved
