"""Read-only full CLI tests; Docker and system operations are mocked."""
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as work:
    work = Path(work)
    script = work / 'check.sh'
    script.write_text(r'''#!/usr/bin/env bash
set -e
export TERM=xterm
curl() { printf '203.0.113.10'; }
export PG_NODE_SOURCE_ONLY=true
source "$CLI_ROOT/pg-node.sh"
# Nothing below may touch a real installation.
APP_DIR="$TEST_DIR/app"; DATA_DIR="$TEST_DIR/data"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"; ENV_FILE="$APP_DIR/.env"
mkdir -p "$APP_DIR" "$DATA_DIR"
usage > "$TEST_DIR/help"
grep -q 'core-update' "$TEST_DIR/help"
grep -q 'renew-cert' "$TEST_DIR/help"
node_version=latest; validate_node_version
node_version=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; validate_node_version
node_version=v0.5.4; if validate_node_version; then exit 10; fi
node_version=dev; if validate_node_version; then exit 11; fi
node_version=pre-release; if validate_node_version; then exit 12; fi
# Updating selects only the fork and leaves all secrets alone.
printf 'API_KEY=keep-this-key\nSSL_CERT_FILE=/var/lib/pg-node/certs/ssl_cert.pem\n' > "$ENV_FILE"
cp "$ENV_FILE" "$TEST_DIR/before-env"
printf 'unchanged' > "$DATA_DIR/cert"
yq() {
 if [ "$2" = '-r' ]; then printf '%s\n' "$MOCK_IMAGE"; else printf '%s\n' "$*" >> "$TEST_DIR/yq"; fi
}
mock_compose() { printf '%s\n' "$*" >> "$TEST_DIR/docker"; }
COMPOSE=mock_compose
MOCK_IMAGE=pasarguard/node:latest
update_node
grep -q 'sellerrest/pasarguard-node:latest' "$TEST_DIR/yq"
cmp "$ENV_FILE" "$TEST_DIR/before-env"
[ "$(cat "$DATA_DIR/cert")" = unchanged ]
rm "$TEST_DIR/yq"
MOCK_IMAGE=sellerrest/pasarguard-node:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
update_node
[ ! -f "$TEST_DIR/yq" ]
# Keep old minimal installer certificate paths matching its container mount.
APP_NAME=vexus-pg-node
printf 'volumes: [%s:/var/lib/pg-node]\n' "$DATA_DIR" > "$COMPOSE_FILE"
sync_env_ssl_paths
cmp "$ENV_FILE" "$TEST_DIR/before-env"
# Dispatch reaches the original CLI commands with arguments intact.
status_command() { echo status; }
logs_command() { echo "logs $*"; }
update_core_command() { echo "core $*"; }
edit_command() { echo edit; }
[ "$(pg_node_main status)" = status ]
[ "$(pg_node_main logs -n)" = 'logs -n' ]
[ "$(pg_node_main core-update --version v1)" = 'core --version v1' ]
[ "$(pg_node_main edit)" = edit ]
grep -q 'image: sellerrest/pasarguard-node:latest' "$CLI_ROOT/docker-compose/node.yml"
[ "$FETCH_REPO" = sellerrest/node ]
echo 'Full CLI checks passed: commands, fork-only updates, pinned versions, secrets preservation.'
''')
    env = dict(os.environ, CLI_ROOT=str(root), TEST_DIR=str(work))
    subprocess.run(['bash', str(script)], env=env, check=True)
