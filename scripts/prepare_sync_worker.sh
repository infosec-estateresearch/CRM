#!/usr/bin/env bash
# Prepare the host for the Salesforce Sync worker (CRM-SYNC-001), dev only. Run as root from the DEPLOYED copy of the
# repository. Nothing here installs or starts a service: the operator does that by hand (docs/SYNC.md), as for every other unit.
#
#   scripts/prepare_sync_worker.sh prepare --unit-out <path> --bridge-net <cidr> [--key-file <file>.er-sync.env]
#       creates the service user crm-sync (no login, no home), sets the ownership and modes of the work and snapshot
#       directories, writes the worker's key file from the er-sync key file that provision_access.py wrote (first time, or to
#       rotate the key), and renders the unit to <path> (a new file; an existing path is refused). <cidr> is the subnet of the
#       dev stack's own Docker network (the operator reads it from Docker; it must be a private /16../24 range)
#   scripts/prepare_sync_worker.sh stage <snapshot-parent>
#       gives the worker ownership of a sealed synthetic <name>-selftest directory that is already under the snapshot
#       directory, so that the loader's own seal check (owned by the running user, 0700/0400) accepts it for the worker
#
# The key is never printed and never put on a command line. The worker holds the key of er-sync, an API account with the
# read-only role. This script reads a key only from a file named *.er-sync.env whose username line says er-sync.
set -euo pipefail
umask 077

USER_NAME=crm-sync
RUNTIME=/srv/CRM/runtime/dev
PORT=8180
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
die() {
    echo "prepare_sync_worker.sh: refusing: $*" >&2
    exit 2
}

[ "$EUID" -eq 0 ] || die "must be run as root"
[ "$#" -ge 1 ] || die "usage: prepare --unit-out PATH --bridge-net CIDR [--key-file F] | stage DIR"
cmd=$1
shift

app_address() {
    local bind
    bind=$(sed -n 's/^CRM_BIND_IP="\{0,1\}\([0-9.]*\)"\{0,1\}$/\1/p' "$RUNTIME/env" | head -n 1)
    case "$bind" in
        10.*.*.* | 192.168.*.* | 172.1[6-9].*.* | 172.2?.*.* | 172.3[01].*.* | 127.0.0.1) printf '%s' "$bind" ;;
        *) die "the dev application's address is not a private IPv4 address" ;;
    esac
}

case "$cmd" in
    prepare)
        unit_out=
        key_file=
        bridge_net=
        while [ "$#" -gt 0 ]; do
            case "$1" in
                --unit-out) [ "$#" -ge 2 ] || die "--unit-out needs a path"; unit_out=$2; shift 2 ;;
                --key-file) [ "$#" -ge 2 ] || die "--key-file needs a path"; key_file=$2; shift 2 ;;
                --bridge-net) [ "$#" -ge 2 ] || die "--bridge-net needs a subnet"; bridge_net=$2; shift 2 ;;
                *) die "unknown argument" ;;
            esac
        done
        [ -n "$unit_out" ] || die "--unit-out is required"
        [[ "$bridge_net" =~ ^(10\.[0-9]{1,3}|172\.(1[6-9]|2[0-9]|3[01])|192\.168)\.[0-9]{1,3}\.0/(1[6-9]|2[0-4])$ ]] || die "--bridge-net must be a private subnet such as the dev stack's Docker network (x.y.z.0/16..24)"
        [ ! -e "$unit_out" ] && [ ! -L "$unit_out" ] || die "the unit path already exists: remove it first"
        [ -d "$(dirname "$unit_out")" ] || die "the unit's directory does not exist"
        [ ! -e "$HERE/.git" ] || die "run this from the deployed copy under /srv/CRM/deploy, not from a working clone"
        case "$HERE" in /srv/CRM/deploy/stack-*) ;; *) die "not a deployed copy: $HERE" ;; esac
        [ "$(stat -c %u "$HERE")" -eq 0 ] || die "the deployed copy must be owned by root"
        template=$HERE/deploy/dev/systemd/crm-sync-worker.service
        [ -f "$template" ] || die "the unit template is missing"
        [ -d "$RUNTIME/sync" ] && [ -d "$RUNTIME/sync-snapshots" ] || die "the dev runtime directories are missing"
        app_ip=$(app_address)
        if ! id "$USER_NAME" > /dev/null 2>&1; then
            useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin --user-group "$USER_NAME"
        fi
        gid=$(id -g "$USER_NAME")
        chown "$USER_NAME:$USER_NAME" "$RUNTIME/sync"
        chmod 0700 "$RUNTIME/sync"
        chown root:"$gid" "$RUNTIME/sync-snapshots"
        chmod 0750 "$RUNTIME/sync-snapshots"
        envfile=$RUNTIME/sync-worker.env
        if [ -n "$key_file" ]; then
            case "$(basename "$key_file")" in *.er-sync.env) ;; *) die "the key file must be the er-sync one (named *.er-sync.env)" ;; esac
            [ -f "$key_file" ] && [ ! -L "$key_file" ] || die "key file missing"
            [ "$(stat -c '%u %a' "$key_file")" = "0 600" ] || die "key file must be owned by root, mode 0600"
            name=$(sed -n 's/^CRM_IMPORT_USERNAME=//p' "$key_file" | head -n 1)
            key=$(sed -n 's/^CRM_IMPORT_API_KEY=//p' "$key_file" | head -n 1)
            [ "$name" = "er-sync" ] || die "that key file is not for er-sync"
            [ -n "$key" ] || die "key file has no key"
            tmp=$(mktemp "$RUNTIME/.sync-worker.env.XXXXXX")
            printf 'CRM_SYNC_APP_HOST=%s\nCRM_SYNC_APP_PORT=%s\nCRM_SYNC_API_KEY=%s\n' "$app_ip" "$PORT" "$key" > "$tmp"
            chown "$USER_NAME:$USER_NAME" "$tmp"
            chmod 0600 "$tmp"
            mv -f -- "$tmp" "$envfile"
        fi
        [ -f "$envfile" ] || die "no key file yet: run again with --key-file <file>.er-sync.env"
        chown "$USER_NAME:$USER_NAME" "$envfile"
        chmod 0600 "$envfile"
        sed -e "s|@STACK@|$HERE|g" -e "s|@APP_IP@|$app_ip|g" -e "s|@BRIDGE_NET@|$bridge_net|g" "$template" > "$unit_out"
        chmod 0644 "$unit_out"
        echo "prepared: user $USER_NAME, directories, key file and the unit at $unit_out (nothing is enabled or started)"
        ;;
    stage)
        [ "$#" -eq 1 ] || die "usage: stage <snapshot-parent>"
        dir=$(realpath -e -- "$1") || die "no such directory"
        case "$dir" in "$RUNTIME/sync-snapshots/"*-selftest) ;; *) die "must be a <name>-selftest directory under the snapshot directory" ;; esac
        [ "$(dirname "$dir")" = "$RUNTIME/sync-snapshots" ] || die "must be directly under the snapshot directory"
        [ -d "$dir" ] && [ ! -L "$dir" ] || die "not a plain directory"
        [ -z "$(find "$dir" ! -type d ! -type f -print -quit)" ] || die "the snapshot contains links or special files"
        chown -R "$USER_NAME:$USER_NAME" -- "$dir"
        echo "staged: $(basename "$dir") is now owned by $USER_NAME (the worker offers it only if the loader's own gate accepts it)"
        ;;
    *) die "usage: prepare --unit-out PATH --bridge-net CIDR [--key-file F] | stage DIR" ;;
esac
