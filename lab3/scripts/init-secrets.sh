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

tmp=$(mktemp secrets/nextcloud.env.XXXXXX)
trap 'rm -f "$tmp"' EXIT
awk '!/^POSTGRES_(USER|PASSWORD)=/' secrets/nextcloud.env > "$tmp"
awk '/^POSTGRES_(USER|PASSWORD)=/' secrets/postgres.env >> "$tmp"

for key in NEXTCLOUD_ADMIN_PASSWORD POSTGRES_USER POSTGRES_PASSWORD; do
    if [ "$(grep -c "^$key=" "$tmp")" -ne 1 ] || ! grep -q "^$key=." "$tmp"; then
        printf 'Проверьте %s в файлах secrets/*.env\n' "$key" >&2
        exit 1
    fi
done

if ! cmp -s "$tmp" secrets/nextcloud.env; then
    mv "$tmp" secrets/nextcloud.env
fi
