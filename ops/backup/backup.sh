#!/usr/bin/env bash
# Writes one encrypted file with everything that cannot be made again: the
# tables of the product and the accounts for signing in.
#
#   DATABASE_URL           the product's database, as its owner
#   ACCOUNTS_DATABASE_URL  the database with the `auth` tables, when it is another one
#   RECIPIENT              the public key, age1... Only the private key opens the file.
set -euo pipefail
: "${DATABASE_URL:?Set DATABASE_URL}" "${RECIPIENT:?Set RECIPIENT to a public key from age-keygen}"

umask 077
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
name="${NAME:-backup-$(date -u +%Y-%m-%dT%H-%M-%SZ)}.tar.age"

pg_dump "$DATABASE_URL" --schema=public --format=custom --no-owner --file="$work/data"
# After the data, so that everybody who appears in the data has an account in it.
# Without their open sessions: after a restore, people sign in again.
pg_dump "${ACCOUNTS_DATABASE_URL:-$DATABASE_URL}" --data-only --format=custom \
    --table=auth.users --table=auth.identities --file="$work/accounts"

tar -C "$work" -cf - data accounts | age --recipient "$RECIPIENT" --output "/backups/$name.part"
mv "/backups/$name.part" "/backups/$name"
echo "$name $(stat -c %s "/backups/$name") bytes"
