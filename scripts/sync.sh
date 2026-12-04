#!/usr/bin/env bash
# Salesforce Sync processor for crm-dev (CRM-SYNC-001).
# Usage (root only):
#   scripts/sync.sh sources           list the synthetic snapshots it would offer (changes nothing)
#   scripts/sync.sh process --once    publish the sources, then carry out ONE preview or confirmed apply
#
# The administrator asks for a preview, reviews it and confirms it in the CRM (Admin > Salesforce Sync). This script is
# the host-side program that carries out what was asked, because only the host can read the sealed snapshots. It is run
# by hand (or by a test); it is not installed as a service.
#
# Guards, checked before anything runs:
#   * the caller is root; the target is dev and cannot be chosen (there is no beta mode);
#   * the snapshot base ($RUNTIME_BASE/dev/sync-snapshots) and the plan base ($RUNTIME_BASE/dev/sync) are root-owned
#     0700 directories; snapshots are only ever read, and only a <name>-selftest/run-N that the loader's own gate accepts
#     as synthetic (sealed, verified, mode selftest) is offered. Nothing under $RUNTIME_BASE/migrate is read;
#   * $RUNTIME_BASE/dev/load.env is a root-owned 0600 regular file with exactly CRM_LOAD_HOST, CRM_LOAD_PORT and
#     CRM_LOAD_API_KEY, parsed, never sourced; CRM_LOAD_HOST must be 127.0.0.1.
# The key is passed as an exported variable, never on a command line, and never printed.
set -euo pipefail
umask 077

# Fixed paths. Tests run a copy with these lines rewritten; nothing else overrides them.
REQUIRED_UID=0
RUNTIME_BASE=/srv/CRM/runtime
REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)

PROG=sync.sh
die() {
    echo "$PROG: refusing to run: $*" >&2
    exit 2
}

[ "$#" -ge 1 ] || die "usage: $PROG sources | process --once"
case "$1" in
    sources) [ "$#" -eq 1 ] || die "usage: $PROG sources" ;;
    process) [ "$#" -eq 2 ] && [ "$2" = "--once" ] || die "usage: $PROG process --once" ;;
    *) die "usage: $PROG sources | process --once" ;;
esac
[ "$EUID" -eq "$REQUIRED_UID" ] || die "must be run as root"

owner_mode() {
    stat -c '%u %a' -- "$1"
}

SNAPSHOT_BASE="$RUNTIME_BASE/dev/sync-snapshots"
PLAN_BASE="$RUNTIME_BASE/dev/sync"
for dir in "$SNAPSHOT_BASE" "$PLAN_BASE"; do
    [ -d "$dir" ] && [ ! -L "$dir" ] || die "missing directory: $dir"
    [ "$(owner_mode "$dir")" = "$REQUIRED_UID 700" ] || die "must be root-owned 0700: $dir"
done

envfile="$RUNTIME_BASE/dev/load.env"
[ -f "$envfile" ] && [ ! -L "$envfile" ] || die "env file missing: $envfile"
[ "$(owner_mode "$envfile")" = "$REQUIRED_UID 600" ] || die "env file must be root-owned 0600: $envfile"
CRM_LOAD_HOST=
CRM_LOAD_PORT=
CRM_LOAD_API_KEY=
seen=" "
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
        ''|'#'*) continue ;;
    esac
    name=${line%%=*}
    [ "$name" != "$line" ] || die "env file: malformed line"
    value=${line#*=}
    case "$name" in
        CRM_LOAD_HOST|CRM_LOAD_PORT|CRM_LOAD_API_KEY) ;;
        *) die "env file: unexpected variable" ;;
    esac
    case "$seen" in
        *" $name "*) die "env file: $name assigned twice" ;;
    esac
    seen="$seen$name "
    printf -v "$name" '%s' "$value"
done < "$envfile"
[ -n "$CRM_LOAD_HOST" ] && [ -n "$CRM_LOAD_PORT" ] && [ -n "$CRM_LOAD_API_KEY" ] || die "env file: a variable is missing"
[ "$CRM_LOAD_HOST" = "127.0.0.1" ] || die "env file: CRM_LOAD_HOST must be 127.0.0.1"
case "$CRM_LOAD_PORT" in
    ''|*[!0-9]*) die "env file: CRM_LOAD_PORT must be a number" ;;
esac

cd /
while IFS= read -r name; do
    case "$name" in
        PATH|LANG|CRM_LOAD_HOST|CRM_LOAD_PORT|CRM_LOAD_API_KEY) ;;
        *) export -n -- "$name" 2>/dev/null || die "cannot clear the environment" ;;
    esac
done < <(compgen -e)
PATH=/usr/sbin:/usr/bin:/sbin:/bin
LANG=C.UTF-8
CRM_SYNC_SNAPSHOT_BASE=$SNAPSHOT_BASE
CRM_SYNC_PLAN_BASE=$PLAN_BASE
CRM_SYNC_REPO=$REPO_DIR
export PATH LANG CRM_LOAD_HOST CRM_LOAD_PORT CRM_LOAD_API_KEY CRM_SYNC_SNAPSHOT_BASE CRM_SYNC_PLAN_BASE CRM_SYNC_REPO
exec python3 -I -B "$REPO_DIR/sync/bin/crm-sync.py" "$@"
