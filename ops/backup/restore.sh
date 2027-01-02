#!/usr/bin/env bash
# Puts one part of a backup into an empty database:
#
#   restore data      before the product starts for the first time
#   restore accounts  after the sign-in service has made its tables
#
#   DATABASE_URL  the database to fill, as its owner
#   BACKUP        the file, in /backups
#   /key          the private key
set -euo pipefail
: "${DATABASE_URL:?Set DATABASE_URL}" "${BACKUP:?Set BACKUP}"
part="${1:?Say data or accounts}"

umask 077
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
ask() { psql "$DATABASE_URL" --no-psqlrc --quiet --tuples-only --no-align --set ON_ERROR_STOP=1 --command "$1"; }
must_be_empty() {
    if [ "$(ask "$1")" != "0" ]; then
        echo "This database already holds $part. Restore into an empty one, so that nothing is lost." >&2
        exit 1
    fi
}

age --decrypt --identity /key "/backups/$BACKUP" | tar -C "$work" -xf -

case "$part" in
data)
    must_be_empty "select count(*) from pg_tables where schemaname = 'public'"
    # The row rules name these roles. The set-up gives them their passwords.
    for role in "${APP_ROLE:-analyzer_app}" "${WORKER_ROLE:-analyzer_worker}"; do
        [ "$(ask "select count(*) from pg_roles where rolname = '$role'")" = 1 ] || ask "create role \"$role\""
    done
    # The schema itself is there already, and the set-up closes it to others.
    pg_restore --list "$work/data" | grep -vE ' (SCHEMA|COMMENT) - (SCHEMA )?public | DEFAULT ACL ' >"$work/list"
    pg_restore --dbname="$DATABASE_URL" --use-list="$work/list" --no-owner --single-transaction --exit-on-error "$work/data"
    # Without a word about the system tables, which belong to the host.
    ask "set client_min_messages = error; analyze"
    ;;
accounts)
    must_be_empty "select count(*) from auth.users"
    pg_restore --dbname="$DATABASE_URL" --data-only --no-owner --single-transaction --exit-on-error "$work/accounts"
    ;;
*)
    echo "Say data or accounts" >&2
    exit 1
    ;;
esac
echo "Restored: $part"
