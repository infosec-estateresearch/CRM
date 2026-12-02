#!/usr/bin/env bash
# The named non-human tooling accounts of CRM-ACC-001B (item 9), set up with the platform's own command-line
# operations inside the application. No person's password is used and none is typed.
#
#   scripts/tooling_account.sh dev|beta bootstrap --secret-file <new private file>
#       Creates the administrator tooling account er-tooling (create-admin-user) if it does not exist, makes
#       a new strong secret in the file (mode 0600, outside the repository, never overwritten), and sets the
#       account's password from it through standard input (set-password). The secret is never in an argument,
#       the environment or the output. Run it once; run it again with a new file to rotate the secret.
#   scripts/tooling_account.sh dev|beta sources <address or CIDR>...
#       Sets the addresses, besides the loopback address, that the tooling accounts may sign in from: the
#       host's own address as the application sees it (toolingAccountSources). With none, the setting is cleared.
#   scripts/tooling_account.sh dev|beta show
#       Prints the setting, and the account list of the application's metadata.
#
# The API accounts (er-reader, er-import) are created by scripts/provision_access.py, signed in as er-tooling.
# Which tasks need which account, and the controls on each, are in docs/ACCESS.md (section "Tooling accounts").
set -euo pipefail
# shellcheck source=lib/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

ACCOUNT=er-tooling

require_target "${1:-}"
shift
cmd=${1:-}
[ -n "$cmd" ] || die "usage: tooling_account.sh dev|beta bootstrap|sources|show ..."
shift
require_env_file
require_runtime_paths

app_exec() {
    compose exec -T -u www-data -w /var/www/html crm-app "$@"
}

new_private_secret_file() {
    local path=$1 repo
    [[ "$path" = /* ]] || die "refusing to run: the secret file must be an absolute path"
    [ ! -e "$path" ] && [ ! -L "$path" ] || die "refusing to overwrite an existing file: $path"
    [ -d "$(dirname -- "$path")" ] || die "the directory of the secret file does not exist: $(dirname -- "$path")"
    repo=$(cd "$CRM_REPO_DIR" && pwd -P)
    case "$(cd "$(dirname -- "$path")" && pwd -P)/" in
        "$repo"/*) die "refusing to run: the secret file must be outside the repository checkout" ;;
    esac
}

case "$cmd" in
bootstrap)
    [ "${1:-}" = --secret-file ] && [ $# -eq 2 ] || die "usage: tooling_account.sh $CRM_TARGET bootstrap --secret-file <new private file>"
    file=$2
    new_private_secret_file "$file"
    (
        umask 077
        set -C
        python3 -I -c 'import secrets, sys; sys.stdout.write(secrets.token_urlsafe(36) + "\n")' > "$file"
    ) || die "cannot create the secret file"
    chmod 0600 -- "$file"
    if app_exec php bin/command create-admin-user "$ACCOUNT" >/dev/null 2>&1; then
        echo "account $ACCOUNT: created"
    else
        echo "account $ACCOUNT: already exists; only its secret is replaced"
    fi
    # The password goes in through standard input, like a typed one; the platform hashes it.
    if ! app_exec php bin/command set-password "$ACCOUNT" < "$file" >/dev/null 2>&1; then
        die "the password of $ACCOUNT could not be set; the new secret file $file is not in use"
    fi
    echo "account $ACCOUNT: password set from $file (mode 0600); keep it outside Git and off shared storage"
    ;;
sources)
    json='[' sep=
    for addr in "$@"; do
        [[ "$addr" =~ ^[0-9A-Fa-f:.]+(/[0-9]{1,3})?$ ]] || die "not an address or CIDR range: $addr"
        json+="$sep\"$addr\""
        sep=,
    done
    json+=']'
    app_exec php bin/command config:set toolingAccountSources "$json" --type=json >/dev/null
    app_exec php bin/command clear-cache >/dev/null
    echo "toolingAccountSources: $json (the loopback address is always allowed)"
    ;;
show)
    echo "toolingAccountSources: $(app_exec php bin/command config:get toolingAccountSources --json || true)"
    python3 -I -c 'import json,sys; [print(n, a["kind"], a["role"] or "-") for n, a in json.load(open(sys.argv[1])).items()]' \
        "$CRM_REPO_DIR/custom/Espo/Custom/Resources/metadata/app/toolingAccounts.json"
    ;;
*)
    die "unknown command: $cmd (bootstrap, sources or show)"
    ;;
esac
