#!/usr/bin/env bash
# Compatibility entry point; the full CLI is pg-node.sh.
set -e
script=$(mktemp)
trap 'rm -f -- "$script"' EXIT
curl -fsSL --retry 3 https://raw.githubusercontent.com/sellerrest/node/main/pg-node.sh -o "$script"
bash "$script" "$@"
