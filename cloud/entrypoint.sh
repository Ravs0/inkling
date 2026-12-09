#!/bin/sh
# Hosting platforms mount the persistent disk owned by root. Hand it to the unprivileged "inkling" user, then run
# the server as that user (never as root).
set -e
DATA_DIR=$(dirname "${INKLING_DB:-/data/licences.db}")
if [ "$(id -u)" = "0" ]; then
    mkdir -p "$DATA_DIR" "${INKLING_WORK:-/tmp/inkling}"
    chown inkling:inkling "$DATA_DIR" "${INKLING_WORK:-/tmp/inkling}"
    [ -f "${INKLING_DB:-/data/licences.db}" ] && chown inkling:inkling "${INKLING_DB:-/data/licences.db}"
    exec setpriv --reuid=inkling --regid=inkling --init-groups "$0" "$@"
fi
if [ "$#" -gt 0 ]; then
    exec "$@"
fi
exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-8080}" --proxy-headers --forwarded-allow-ips='*' \
    --timeout-keep-alive 75 --no-access-log
