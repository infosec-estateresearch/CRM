#!/usr/bin/env bash
# Salesforce Sync processor for crm-dev (CRM-SYNC-001).
# Usage (as the service user crm-sync only):
#   scripts/sync.sh sources           list the synthetic snapshots it would offer (changes nothing)
#   scripts/sync.sh process --once    publish the sources, then carry out ONE preview or confirmed apply
#   scripts/sync.sh worker            the same, repeatedly; this is what the crm-sync-worker service runs
#
# The administrator asks for a preview, reviews it and confirms it in the CRM (Admin > Salesforce Sync). This script is
# the host-side program that carries out what was asked, because only the host can read the sealed snapshots. It starts
# nothing by itself: with nothing requested it only asks again after a pause. It extracts nothing and has no schedule.
#
# Guards, checked before anything runs:
#   * the caller is the service user crm-sync (an unprivileged account with no login shell and no other duty); the
#     target is dev and cannot be chosen (there is no beta mode);
#   * the plan base ($RUNTIME_BASE/dev/sync) is owned by crm-sync, 0700; the snapshot base ($RUNTIME_BASE/dev/sync-snapshots)
#     is owned by root, group crm-sync, 0750: the processor can read sealed synthetic snapshots and cannot change them.
#     Only a <name>-selftest/run-N that the loader's own gate accepts as synthetic (sealed, verified, mode selftest) is
#     offered. Nothing under $RUNTIME_BASE/migrate is read;
#   * $RUNTIME_BASE/dev/sync-worker.env is a crm-sync-owned 0600 regular file with exactly CRM_SYNC_APP_HOST,
#     CRM_SYNC_APP_PORT and CRM_SYNC_API_KEY (the key of the read-only API account er-sync), parsed, never sourced;
#     CRM_SYNC_APP_HOST must be an IPv4 address in a private range.
# The key is passed as an exported variable, never on a command line, and never printed.
set -euo pipefail
umask 077

# Fixed paths. Tests run a copy with these lines rewritten; nothing else overrides them.
REQUIRED_USER=crm-sync
RUNTIME_BASE=/srv/CRM/runtime
REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)

PROG=sync.sh
die() {
    echo "$PROG: refusing to run: $*" >&2
    exit 2
}

[ "$#" -ge 1 ] || die "usage: $PROG sources | process --once | worker"
case "$1" in
    sources | worker) [ "$#" -eq 1 ] || die "usage: $PROG $1" ;;
    process) [ "$#" -eq 2 ] && [ "$2" = "--once" ] || die "usage: $PROG process --once" ;;
    *) die "usage: $PROG sources | process --once | worker" ;;
esac
SERVICE_UID=$(id -u "$REQUIRED_USER" 2> /dev/null) || die "the service user $REQUIRED_USER does not exist"
SERVICE_GID=$(id -g "$REQUIRED_USER")
[ "$SERVICE_UID" -ne 0 ] || die "the service user must not be root"
[ "$EUID" -eq "$SERVICE_UID" ] || die "must be run as $REQUIRED_USER"

owner_mode() {
    stat -c '%u %a' -- "$1"
}

SNAPSHOT_BASE="$RUNTIME_BASE/dev/sync-snapshots"
PLAN_BASE="$RUNTIME_BASE/dev/sync"
[ -d "$SNAPSHOT_BASE" ] && [ ! -L "$SNAPSHOT_BASE" ] || die "missing directory: $SNAPSHOT_BASE"
[ "$(stat -c '%u %g %a' -- "$SNAPSHOT_BASE")" = "0 $SERVICE_GID 750" ] || die "must be root-owned, group $REQUIRED_USER, 0750: $SNAPSHOT_BASE"
[ -d "$PLAN_BASE" ] && [ ! -L "$PLAN_BASE" ] || die "missing directory: $PLAN_BASE"
[ "$(owner_mode "$PLAN_BASE")" = "$SERVICE_UID 700" ] || die "must be owned by $REQUIRED_USER, 0700: $PLAN_BASE"

envfile="$RUNTIME_BASE/dev/sync-worker.env"
[ -f "$envfile" ] && [ ! -L "$envfile" ] || die "env file missing: $envfile"
[ "$(owner_mode "$envfile")" = "$SERVICE_UID 600" ] || die "env file must be owned by $REQUIRED_USER, 0600: $envfile"
CRM_SYNC_APP_HOST=
CRM_SYNC_APP_PORT=
CRM_SYNC_API_KEY=
seen=" "
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
        '' | '#'*) continue ;;
    esac
    name=${line%%=*}
    [ "$name" != "$line" ] || die "env file: malformed line"
    value=${line#*=}
    case "$name" in
        CRM_SYNC_APP_HOST | CRM_SYNC_APP_PORT | CRM_SYNC_API_KEY) ;;
        *) die "env file: unexpected variable" ;;
    esac
    case "$seen" in
        *" $name "*) die "env file: $name assigned twice" ;;
    esac
    seen="$seen$name "
    printf -v "$name" '%s' "$value"
done < "$envfile"
[ -n "$CRM_SYNC_APP_HOST" ] && [ -n "$CRM_SYNC_APP_PORT" ] && [ -n "$CRM_SYNC_API_KEY" ] || die "env file: a variable is missing"
case "$CRM_SYNC_APP_HOST" in
    127.0.0.1 | 10.*.*.* | 192.168.*.* | 172.1[6-9].*.* | 172.2?.*.* | 172.3[01].*.*) ;;
    *) die "env file: CRM_SYNC_APP_HOST must be a private IPv4 address" ;;
esac
case "$CRM_SYNC_APP_HOST$CRM_SYNC_APP_PORT" in
    *[!0-9.]*) die "env file: host or port is not numeric" ;;
esac

cd /
while IFS= read -r name; do
    case "$name" in
        PATH | LANG | CRM_SYNC_APP_HOST | CRM_SYNC_APP_PORT | CRM_SYNC_API_KEY) ;;
        *) export -n -- "$name" 2> /dev/null || die "cannot clear the environment" ;;
    esac
done < <(compgen -e)
PATH=/usr/sbin:/usr/bin:/sbin:/bin
LANG=C.UTF-8
CRM_SYNC_SNAPSHOT_BASE=$SNAPSHOT_BASE
CRM_SYNC_PLAN_BASE=$PLAN_BASE
CRM_SYNC_REPO=$REPO_DIR
export PATH LANG CRM_SYNC_APP_HOST CRM_SYNC_APP_PORT CRM_SYNC_API_KEY CRM_SYNC_SNAPSHOT_BASE CRM_SYNC_PLAN_BASE CRM_SYNC_REPO
if [ "$1" = "worker" ]; then
    exec 9> "$PLAN_BASE/.worker.lock"
    flock -n 9 || die "a worker is already running"
fi
exec python3 -I -B "$REPO_DIR/sync/bin/crm-sync.py" "$@"
