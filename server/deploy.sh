#!/bin/bash
# Copy the project to a server over SSH, build, run the tests in the image, then (re)start it.
# Usage: server/deploy.sh [ssh-host]   (default: $MEMESERVER_SSH or "my-server")
# The server's own server/.env, its pictures and its volumes are never touched. COMPOSE_PROFILES=gpu in that .env
# builds, tests and starts the models service as well.
set -euo pipefail
cd "$(dirname "$0")/.."
HOST="${1:-${MEMESERVER_SSH:-my-server}}"
DIR="${MEMESERVER_DIR:-Desktop/meme-server}"
rsync -az --delete --exclude .git --exclude '.venv*' --exclude .tmp --exclude __pycache__ --exclude '*.egg-info' \
  --exclude .pytest_cache --exclude .ruff_cache --exclude .DS_Store --exclude server/.env --exclude server/store \
  --exclude /android/ --exclude /brand/ --exclude /store/ --exclude /data/ ./ "$HOST:$DIR/"
ssh "$HOST" bash -s -- "$DIR" <<'REMOTE'
set -euo pipefail
cd ~/"$1/server"
PORT=$(sed -n 's/^MEMESERVER_PORT=//p' .env 2>/dev/null | tail -1 | tr -d "\"' " || true)
PORT="${PORT:-8740}"
services=$(docker compose config --services)

tested() {  # name, image, folder with the tests, more options for docker
  local log="/tmp/meme-server-$1-tests.log"
  if ! docker run --rm --init --network none "${@:4}" --entrypoint python "$2" -m pytest -q -p no:cacheprovider "$3" > "$log" 2>&1; then
    tail -20 "$log"; echo "The $1 tests failed, so nothing was restarted. See $log on the server."; exit 1
  fi
  echo "$1: $(tail -1 "$log")"
}

# Without build notes in them, images that didn't change keep their id, and their container is left running.
export BUILDX_NO_DEFAULT_ATTESTATIONS=1
docker compose build -q
tested api meme-server-api /src/tests
if grep -qx models <<< "$services"; then
  tested models meme-server-models /src/tests
fi

# Docker would make a missing pictures folder as root, and the server couldn't write to it.
docker compose config --format json | grep -o '"source": *"/[^"]*"' | cut -d'"' -f4 | while read -r folder; do mkdir -p "$folder"; done
docker compose up -d 2>&1 | tail -3
for s in $services; do
  image="meme-server-$s"
  want=$(docker image inspect -f '{{.Id}}' "$image"); got=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.image"}}' "$image-1")
  [ "$want" = "$got" ] || { echo "The running $s container isn't the new build."; exit 1; }
done
for _ in $(seq 1 30); do
  h=$(curl -fsS -m 3 "http://127.0.0.1:$PORT/api/v1/health" 2>/dev/null || true)
  case "$h" in *meme-server*) echo "$h"; exit 0;; esac
  sleep 2
done
echo "Meme Server isn't answering on port $PORT (got: $h). See: docker logs meme-server-api-1"; exit 1
REMOTE
