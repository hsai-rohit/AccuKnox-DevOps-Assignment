#!/usr/bin/env bash
set -euo pipefail
image=${1:?provide image reference}
name="wisecow-ci-${GITHUB_RUN_ID:-local}-$$"
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; }
trap cleanup EXIT
docker run -d --name "$name" --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1::4499 "$image" >/dev/null
port=$(docker port "$name" 4499/tcp | sed 's/.*://')
[[ $(docker exec "$name" id -u) == 10001 ]]
docker exec "$name" sh -c 'test ! -w / && touch /tmp/check'
for i in {1..30}; do
  if curl --silent --fail --max-time 2 "http://127.0.0.1:$port/" -o /tmp/wisecow-ci-response; then break; fi
  sleep 1
done
for ((i=0; i<20; i++)); do
  curl --silent --fail --max-time 5 "http://127.0.0.1:$port/" -o /tmp/wisecow-ci-response
  grep -Fq '^__^' /tmp/wisecow-ci-response
done
docker stop --time 5 "$name" >/dev/null
[[ $(docker inspect --format '{{.State.ExitCode}}' "$name") == 143 ]]
echo 'Image HTTP, non-root, read-only root, temporary storage and shutdown checks passed.'
