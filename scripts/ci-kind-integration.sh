#!/usr/bin/env bash
set -euo pipefail

# This script is intended for a disposable GitHub-hosted runner only.
: "${RUNNER_TEMP:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}" "${GITHUB_TOKEN:?}" "${PUBLISHED_IMAGE:?}" "${PUBLISHED_ID:?}" "${GITHUB_RUN_ID:?}"
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ && "$GITHUB_RUN_ID" =~ ^[0-9]+$ ]]
cluster="wisecow-ci-$GITHUB_RUN_ID"
image="ghcr.io/${GITHUB_REPOSITORY,,}:$GITHUB_SHA"
work=$(mktemp -d "$RUNNER_TEMP/wisecow-ci.XXXXXX")
chmod 700 "$work"
export KUBECONFIG="$work/kubeconfig" DOCKER_CONFIG="$work/docker"
mkdir -m 700 "$DOCKER_CONFIG"
cleanup() {
  if [[ -n "${forward_pid:-}" ]]; then kill "$forward_pid" 2>/dev/null || true; fi
  kind delete cluster --name "$cluster" --kubeconfig "$KUBECONFIG" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

printf '%s' "$GITHUB_TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin >/dev/null
docker pull "$image"
[[ $(docker image inspect --format '{{.Id}}' "$image") == "$PUBLISHED_ID" ]]
[[ $(docker image inspect --format '{{index .RepoDigests 0}}' "$image") == "$PUBLISHED_IMAGE" ]]
previous=''
if git rev-parse --verify "${GITHUB_SHA}^" >/dev/null 2>&1; then
  while IFS= read -r sha; do
    candidate="ghcr.io/${GITHUB_REPOSITORY,,}:$sha"
    if docker manifest inspect "$candidate" >/dev/null 2>&1; then previous="$candidate"; break; fi
  done < <(git rev-list "${GITHUB_SHA}^" --max-count=100)
fi
if [[ -n "$previous" ]]; then
  docker pull "$previous"
  [[ $(docker image inspect --format '{{.Id}}' "$previous") != "$PUBLISHED_ID" ]] || { echo 'Published commits resolve to the same image ID'; exit 1; }
  initial="$previous"
  echo "Initial image: $initial; update image: $image"
else
  initial="$image"
  echo 'No earlier published ancestor found; testing first deployment and same-image restart only.'
fi

curl -fsSL -o "$work/kind" https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64
printf '%s  %s\n' 'aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d' "$work/kind" | sha256sum -c -
chmod +x "$work/kind"
export PATH="$work:$PATH"
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG" --image 'kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed' --wait 180s
[[ $(kubectl config current-context) == "kind-$cluster" ]]
kind load docker-image "$image" --name "$cluster"
if [[ "$initial" != "$image" ]]; then kind load docker-image "$initial" --name "$cluster"; fi

curl -fsSL -o "$work/contour.zip" https://github.com/projectcontour/contour/archive/refs/tags/v1.33.8.zip
printf '%s  %s\n' '22daa3d01406417d9c47d421c3fa312854b79920035b2e7fad852f492f6c3ea3' "$work/contour.zip" | sha256sum -c -
python scripts/prepare-contour.py "$work/contour.zip" "$work/contour"
kubectl apply -f "$work/contour" >/dev/null
kubectl -n projectcontour rollout status deployment/contour --timeout=240s
kubectl -n projectcontour rollout status daemonset/envoy --timeout=240s
kubectl apply -f kubernetes/namespace.yaml >/dev/null

# Only public certificate metadata is printed; keys and certificate files remain in RUNNER_TEMP.
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$work/ca.key" -out "$work/ca.crt" -days 1 -subj '/CN=Wisecow CI CA' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' -addext 'subjectKeyIdentifier=hash' 2>/dev/null
openssl req -new -newkey rsa:2048 -nodes -keyout "$work/tls.key" -out "$work/tls.csr" -subj '/CN=wisecow.local' 2>/dev/null
printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nsubjectAltName=DNS:wisecow.local\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n' > "$work/extensions.cnf"
openssl x509 -req -in "$work/tls.csr" -CA "$work/ca.crt" -CAkey "$work/ca.key" -CAcreateserial -out "$work/tls.crt" -days 1 -extfile "$work/extensions.cnf" 2>/dev/null
openssl verify -x509_strict -verify_hostname wisecow.local -CAfile "$work/ca.crt" "$work/tls.crt"
kubectl -n wisecow create secret tls wisecow-tls --cert="$work/tls.crt" --key="$work/tls.key" >/dev/null

cp -R kubernetes "$work/manifests"
INITIAL_IMAGE="$initial" MANIFEST="$work/manifests/deployment.yaml" python - <<'PY'
import os
from pathlib import Path
p = Path(os.environ['MANIFEST'])
s = p.read_text()
old = 'image: wisecow:phase7-ubuntu-20261219'
if s.count(old) != 1:
    raise SystemExit('Unexpected Deployment image; refusing to deploy')
p.write_text(s.replace(old, 'image: ' + os.environ['INITIAL_IMAGE']))
PY
kubectl apply -k "$work/manifests" >/dev/null
kubectl -n wisecow rollout status deployment/wisecow --timeout=180s

verify_image() {
  local expected="$1" config_id
  # Docker may report a manifest digest; CRI reports the OCI config digest.
  docker image save "$expected" -o "$work/image.tar"
  config_id=$(IMAGE_TAR="$work/image.tar" python - <<'PYIMAGE'
import hashlib, json, os, tarfile
with tarfile.open(os.environ['IMAGE_TAR']) as archive:
    manifest = json.load(archive.extractfile('manifest.json'))[0]
    config = archive.extractfile(manifest['Config']).read()
    print('sha256:' + hashlib.sha256(config).hexdigest())
PYIMAGE
  )
  kubectl -n wisecow get pods -l app=wisecow -o json > "$work/pods.json"
  docker exec "$cluster-control-plane" crictl inspecti "$expected" > "$work/cri.json"
  EXPECTED="$expected" CONFIG_ID="$config_id" PODS="$work/pods.json" CRI="$work/cri.json" python - <<'PY'
import json, os
from pathlib import Path
all_pods = json.loads(Path(os.environ['PODS']).read_text())['items']
pods = [pod for pod in all_pods if not pod['metadata'].get('deletionTimestamp')]
cri = json.loads(Path(os.environ['CRI']).read_text())['status']
assert cri['id'] == os.environ['CONFIG_ID'], f"Node config {cri['id']} differs from pulled config {os.environ['CONFIG_ID']}"
assert len(pods) == 2, f'Expected two Pods, got {len(pods)}'
for pod in pods:
    c = pod['status']['containerStatuses'][0]
    assert c['ready'] and c['image'] == os.environ['EXPECTED'], 'Pod image or readiness mismatch'
    assert c['imageID'] in cri['repoDigests'], 'Pod image digest not mapped to node image'
print('Two Ready Pods match image and node image ID:', os.environ['EXPECTED'], cri['id'])
PY
}
verify_image "$initial"
if [[ "$initial" != "$image" ]]; then
  kubectl -n wisecow set image deployment/wisecow "wisecow=$image" >/dev/null
  echo 'Testing rollout between two published commits.'
else
  kubectl -n wisecow rollout restart deployment/wisecow >/dev/null
fi
kubectl -n wisecow rollout status deployment/wisecow --timeout=180s
verify_image "$image"
kubectl -n wisecow get endpointslice -l kubernetes.io/service-name=wisecow -o json > "$work/endpoints.json"
ENDPOINTS="$work/endpoints.json" python - <<'PY'
import json, os
from pathlib import Path
items = json.loads(Path(os.environ['ENDPOINTS']).read_text())['items']
ready = [e for s in items for e in s.get('endpoints', []) if e.get('conditions', {}).get('ready')]
assert len(ready) == 2, f'Expected two ready endpoints, got {len(ready)}'
print('Service has two ready endpoints')
PY
kubectl -n wisecow port-forward --address 127.0.0.1 service/wisecow 18080:80 >"$work/service-forward.log" 2>&1 &
forward_pid=$!
for ((i=0; i<30; i++)); do
  if curl -fsS --max-time 3 http://127.0.0.1:18080/ -o "$work/response" 2>/dev/null; then break; fi
  sleep 1
done
grep -Fq '(__)' "$work/response"
kill "$forward_pid"; wait "$forward_pid" 2>/dev/null || true; forward_pid=''
kubectl -n projectcontour port-forward --address 127.0.0.1 service/envoy 18443:443 >"$work/envoy-forward.log" 2>&1 &
forward_pid=$!
for ((i=0; i<30; i++)); do
  if python scripts/verify-local-https.py --ca "$work/ca.crt" >"$work/https.log" 2>&1; then break; fi
  sleep 2
done
cat "$work/https.log"
grep -Fq 'Trusted HTTPS: 200' "$work/https.log"
echo 'Disposable Kubernetes integration passed.'
