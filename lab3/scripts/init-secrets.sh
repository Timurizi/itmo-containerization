#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
umask 077
mkdir -p secrets

if [ ! -e secrets/postgres.env ]; then
    password=$(openssl rand -hex 24)
    (set -C; printf 'POSTGRES_USER=labuser\nPOSTGRES_PASSWORD=%s\n' "$password" > secrets/postgres.env)
fi
if [ ! -e secrets/nextcloud.env ]; then
    password=$(openssl rand -hex 24)
    (set -C; printf 'NEXTCLOUD_ADMIN_PASSWORD=%s\n' "$password" > secrets/nextcloud.env)
fi
