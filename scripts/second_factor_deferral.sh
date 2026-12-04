#!/usr/bin/env bash
# Development only: leave the authenticator (second factor) for later, on the Product Owner's instruction.
#
# While the key crmSecondFactorDeferred is true on the DEVELOPMENT stack, a human account is clear as soon as its
# temporary password has been changed; the authenticator is optional (it can still be enrolled, and is then asked
# for). Passwords stay at 14 characters, recovery routes stay closed, every other release setting is untouched.
# Nothing here exists for beta: the beta release script sets the key to false and reads it back, and this script
# refuses to run for anything but dev.
#
# Usage: scripts/second_factor_deferral.sh dev on|off|status
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=lib/common.sh
. "$here/lib/common.sh"
# shellcheck source=deploy_release.sh
. "$here/deploy_release.sh"

[ "${1:-}" = dev ] || die "the second-factor deferral exists for the development stack only (usage: dev on|off|status)"
mode=${2:-status}
case "$mode" in
    on) value=true ;;
    off) value=false ;;
    status) value= ;;
    *) die "usage: second_factor_deferral.sh dev on|off|status" ;;
esac

require_target dev
require_env_file
require_runtime_paths

if [ -n "$value" ]; then
    compose exec -T -u www-data -w /var/www/html crm-app php bin/command config:set crmSecondFactorDeferred "$value" --type=bool </dev/null \
        || die "config:set crmSecondFactorDeferred failed"
    compose exec -T -u www-data -w /var/www/html crm-app php bin/command clear-cache </dev/null >/dev/null
fi

got=$(compose exec -T -u www-data -w /var/www/html crm-app php -r "$(stored_setting_php crmSecondFactorDeferred)" </dev/null)
[ -z "$value" ] || [ "$got" = "$value" ] || die "crmSecondFactorDeferred read back as '$got', not $value"
echo "crmSecondFactorDeferred: ${got:-unset}"
