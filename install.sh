#!/usr/bin/env bash
# Installs sellerrest/node, including per-inbound Xray traffic accounting.
set -Eeuo pipefail
umask 077

REPO=sellerrest/node
APP_DIR=/opt/vexus-pg-node
DATA_DIR=/var/lib/vexus-pg-node
COMMAND=${1:-install}
if [[ "$COMMAND" == --help || "$COMMAND" == help ]]; then
    echo 'Usage: sudo bash install.sh [install|update]'
    echo 'Optional: NODE_IP=<public IP> SERVICE_PORT=62050 FORK_REF=<commit SHA>'
    echo 'Data: /var/lib/vexus-pg-node; configuration: /opt/vexus-pg-node'
    exit 0
fi
[[ "$COMMAND" == install || "$COMMAND" == update ]] || { echo 'Unknown command' >&2; exit 1; }
[[ $EUID -eq 0 ]] || { echo 'Run as root (sudo bash install.sh).' >&2; exit 1; }
[[ $(uname -s) == Linux ]] || { echo 'Linux is required.' >&2; exit 1; }
case $(uname -m) in x86_64|aarch64|arm64) ;; *) echo 'Only amd64 and arm64 are supported.' >&2; exit 1;; esac
if [[ "$COMMAND" == install && -e "$APP_DIR/docker-compose.yml" ]]; then
    echo 'Already installed. Use update; certificates and API key will be preserved.' >&2
    exit 1
fi
if [[ "$COMMAND" == update && ! -f "$APP_DIR/.env" ]]; then
    echo 'No existing installation to update.' >&2; exit 1
fi

if ! command -v curl >/dev/null || ! command -v openssl >/dev/null; then
    command -v apt-get >/dev/null || { echo 'Install curl and openssl first.' >&2; exit 1; }
    apt-get update
    apt-get install -y curl openssl ca-certificates
fi
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT
if ! command -v docker >/dev/null; then
    curl -fsSL --retry 3 https://get.docker.com -o "$WORK/docker-install.sh"
    sh "$WORK/docker-install.sh"
fi
docker compose version >/dev/null || { echo 'Docker Compose v2 plugin is required.' >&2; exit 1; }
docker info >/dev/null

# Resolve once, then download an immutable source snapshot of OUR fork.
REF=${FORK_REF:-}
if [[ -z "$REF" ]]; then
    REF=$(curl -fsSL --retry 3 "https://api.github.com/repos/$REPO/commits/main" |
        sed -n 's/^  "sha": "\([0-9a-f]*\)",$/\1/p' | head -n 1)
fi
[[ "$REF" =~ ^[0-9a-f]{40}$ ]] || { echo 'Cannot resolve fork commit; use FORK_REF=<40-character SHA>.' >&2; exit 1; }
IMAGE="sellerrest/pasarguard-node:$REF"
echo "Installing Vexus PasarGuard Node: $REPO@$REF"
if docker pull "$IMAGE"; then
    echo 'Downloaded the prebuilt Vexus fork image.'
else
    echo 'Prebuilt image is not available yet; building this exact fork commit locally.'
    curl -fsSL --retry 3 "https://codeload.github.com/$REPO/tar.gz/$REF" -o "$WORK/source.tar.gz"
    mkdir "$WORK/source"
    tar -xzf "$WORK/source.tar.gz" --strip-components=1 -C "$WORK/source"
    IMAGE="vexus-pg-node:fork-$REF"
    # Complete the build before touching an existing running installation.
    docker build --label "org.opencontainers.image.revision=$REF" -t "$IMAGE" "$WORK/source"
fi

mkdir -p "$APP_DIR" "$DATA_DIR/certs"
if [[ ! -f "$APP_DIR/.env" ]]; then
    PORT=${SERVICE_PORT:-62050}
    [[ "$PORT" =~ ^[0-9]{1,5}$ ]] && (( 10#$PORT >= 1 && 10#$PORT <= 65535 )) || { echo 'Invalid SERVICE_PORT.' >&2; exit 1; }
    IP=${NODE_IP:-$(curl -4 -fsS --max-time 10 https://api.ipify.org || true)}
    [[ "$IP" =~ ^[0-9a-fA-F:.]+$ ]] || { echo 'Set NODE_IP to the public IP of this server.' >&2; exit 1; }
    if command -v ss >/dev/null && ss -H -ltn "sport = :$PORT" | grep -q .; then
        echo "API port $PORT is already occupied. Existing node was not changed." >&2; exit 1
    fi
    KEY=$(cat /proc/sys/kernel/random/uuid)
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
        -subj '/CN=Vexus Node' -addext "subjectAltName=IP:$IP,IP:127.0.0.1,DNS:localhost" \
        -keyout "$DATA_DIR/certs/ssl_key.pem" -out "$DATA_DIR/certs/ssl_cert.pem"
    printf 'SERVICE_PORT=%s\nSERVICE_PROTOCOL=grpc\nAPI_KEY=%s\nSSL_CERT_FILE=/var/lib/pg-node/certs/ssl_cert.pem\nSSL_KEY_FILE=/var/lib/pg-node/certs/ssl_key.pem\nGENERATED_CONFIG_PATH=/var/lib/pg-node/generated\n' "$PORT" "$KEY" > "$APP_DIR/.env"
    printf '%s\n' "$IP" > "$APP_DIR/node-ip"
fi
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
if [[ -f "$APP_DIR/docker-compose.yml" ]]; then
    cp -p "$APP_DIR/docker-compose.yml" "$APP_DIR/docker-compose.$STAMP.bak.yml"
fi
cat > "$WORK/docker-compose.yml" <<EOF
services:
  node:
    image: $IMAGE
    pull_policy: never
    container_name: vexus-pg-node
    restart: unless-stopped
    network_mode: host
    cap_add: [NET_ADMIN]
    env_file: [.env]
    volumes:
      - $DATA_DIR:/var/lib/pg-node
EOF
cp "$WORK/docker-compose.yml" "$APP_DIR/docker-compose.yml"
chmod 600 "$APP_DIR/.env" "$DATA_DIR/certs/ssl_key.pem"
docker compose --project-directory "$APP_DIR" -p vexus-pg-node config --quiet
docker compose --project-directory "$APP_DIR" -p vexus-pg-node up -d
sleep 3
[[ $(docker inspect -f '{{.State.Running}}' vexus-pg-node) == true ]] || {
    docker logs --tail 30 vexus-pg-node; echo 'Node failed to start.' >&2; exit 1;
}
printf '%s\n' "$REF" > "$APP_DIR/source-commit"
echo 'Vexus fork installed. Add the node to your panel using gRPC.'
echo "Address: $(cat "$APP_DIR/node-ip")"
grep -E '^(SERVICE_PORT|API_KEY)=' "$APP_DIR/.env"
echo 'Certificate (paste the complete PEM into the panel):'
cat "$DATA_DIR/certs/ssl_cert.pem"
echo "Logs: docker logs -f vexus-pg-node"
echo "Update: download this script again and run: sudo bash install.sh update"
