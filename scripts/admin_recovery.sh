#!/usr/bin/env bash
# Recover an account that cannot sign in (a lost password, a lost authenticator, or both), including the last
# administrator, from the server. Needs control of the host: it runs a console command inside the application
# container; there is no network route to it.
#
#   scripts/admin_recovery.sh dev|beta <account name> --password-file <new private file>
#
# A new temporary password is made here (strong, never shown), written only to the new private file (mode 0600,
# never overwritten) and passed to the command on standard input. The command sets it, removes the account's second
# factor, ends its earlier sessions and records the event (Classes/ConsoleCommands/AdminRecovery.php). The account
# must then sign in with the temporary password, enrol an authenticator and choose its own password. Hand the file
# to the account's owner by a private route and delete it afterwards. For the administrator tooling account,
# enrol it again with scripts/tooling_account.sh after the recovery. The runbook is docs/ACCESS.md.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=lib/common.sh
. "$here/lib/common.sh"

require_target "${1:-}"
shift
account=${1:-}
[ -n "$account" ] && [[ "$account" =~ ^[A-Za-z0-9._@-]{1,100}$ ]] || die "usage: admin_recovery.sh dev|beta <account name> --password-file <new private file>"
shift
[ "${1:-}" = --password-file ] && [ $# -eq 2 ] || die "usage: admin_recovery.sh $CRM_TARGET $account --password-file <new private file>"
file=$2
[[ "$file" = /* ]] || die "refusing to run: the password file must be an absolute path"
[ ! -e "$file" ] && [ ! -L "$file" ] || die "refusing to overwrite an existing file: $file"
[ -d "$(dirname -- "$file")" ] || die "the directory of the password file does not exist"
repo=$(cd "$here/.." && pwd -P)
case "$(cd "$(dirname -- "$file")" && pwd -P)/" in
    "$repo"/*) die "refusing to run: the password file must be outside the repository checkout" ;;
esac
require_env_file
require_runtime_paths

(
    umask 077
    set -C
    PYTHONPATH="$here" python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import account_setup; sys.stdout.write(account_setup.strong_password(24) + "\n")' "$here" > "$file"
) || die "cannot create the password file"
chmod 0600 -- "$file"
if ! compose exec -T -u www-data -w /var/www/html crm-app php bin/command admin-recovery "$account" < "$file"; then
    rm -f -- "$file"
    die "recovery of $account failed; nothing was changed and the password file was removed"
fi
echo "temporary password for $account is in $file (mode 0600); the account must enrol an authenticator and choose its own password"
