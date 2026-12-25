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
APP_NAME=pg-node
APP_DIR="$TEST_DIR/app"; DATA_DIR="$TEST_DIR/data"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"; ENV_FILE="$APP_DIR/.env"
mkdir -p "$APP_DIR" "$DATA_DIR"
usage > "$TEST_DIR/help"
grep -q 'core-update' "$TEST_DIR/help"
grep -q 'renew-cert' "$TEST_DIR/help"
# Original version handling remains intact, including upstream release validation.
node_version=invalid
if validate_node_version; then exit 10; fi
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
echo 'Full CLI checks passed: commands, original dispatch and help.'
''')
    env = dict(os.environ, CLI_ROOT=str(root), TEST_DIR=str(work))
    subprocess.run(['bash', str(script)], env=env, check=True)

# Prove that all upstream behaviour is unchanged: reverse only the seven
# repository/image-related line replacements and compare the complete script.
import hashlib
expected = 'bed5b45e49304106cbd7709930b83bcf47f29322ff0c69bc9bc28133e8547595'
lib_hashes = {'common.sh': '5e922a3f0124e79ceb84287e81881d900b8d7c348b5c35f89d15f8e9b0fcbd94', 'docker.sh': '0de3b5d1ed4e26ba4097d82567a607436cdad57b50453d286d258dca2caffe31', 'github.sh': '3dff27cd5f869b12a9043084d9c023aec3718bde34b91e492a65fa28c668c7ec', 'system.sh': '25a665482b42af1d4322f1b1d7dbd4954679eaf38416a75d167d07272fe49243'}
text = (root / 'pg-node.sh').read_text(encoding='utf-8')
text = text.replace('FETCH_REPO="sellerrest/node"', 'FETCH_REPO="PasarGuard/scripts"')
text = text.replace('install_shared_libs_from_repo "PasarGuard/scripts"', 'install_shared_libs_from_repo "$FETCH_REPO"')
text = text.replace('COMPOSE_FILES_URL_PREFIX="https://raw.githubusercontent.com/sellerrest/node/main/docker-compose"', 'COMPOSE_FILES_URL_PREFIX="https://raw.githubusercontent.com/PasarGuard/scripts/main/docker-compose"')
text = text.replace('sellerrest\\/pasarguard-node(:|$)', 'pasarguard\\/node(:|$)').replace('sellerrest/pasarguard-node images', 'pasarguard/node images')
assert hashlib.sha256(text.encode()).hexdigest() == expected, 'Unexpected changes to upstream CLI'
for name, digest in lib_hashes.items():
    assert hashlib.sha256((root / 'lib' / name).read_bytes()).hexdigest() == digest, name
print('Exact upstream CLI and unmodified shared libraries verified.')
