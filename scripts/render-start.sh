#!/bin/sh
# Render entrypoint: give the persistent disk to the sellbird user, then run
# the hosted dashboard as that user (never as root).
set -e
HOME_DIR="${SELLBIRD_HOME:-/data}"
mkdir -p "$HOME_DIR"
chown -R sellbird:sellbird "$HOME_DIR"
exec setpriv --reuid=sellbird --regid=sellbird --init-groups \
  env HOME=/home/sellbird PATH="/home/sellbird/.local/bin:$PATH" \
  python -m sellbird.hosted "$@"
