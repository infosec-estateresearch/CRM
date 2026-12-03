#!/usr/bin/env bash
# Apply config/release-settings.json to a running stack and read each setting back as the platform stores it
# (the same functions the beta release script uses, scripts/deploy_release.sh). Any missing, unknown or wrong
# value fails. The beta release script does this as step 6b of a release; this script does it alone, for the
# development stack, and for either stack when only the settings changed (for example the password and
# second-factor settings of CRM-ACC-001C).
# Usage: scripts/apply_settings.sh dev|beta
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=lib/common.sh
. "$here/lib/common.sh"
# shellcheck source=deploy_release.sh
. "$here/deploy_release.sh"

require_target "${1:-}"
require_env_file
require_runtime_paths

rows=$(python3 -I -B "$here/release_settings.py" "$here/../config/release-settings.json") \
    || die "release settings are invalid"
[ -n "$rows" ] || die "release settings list nothing"
while IFS=$'\t' read -r name kind value expect; do
    [[ "$name" =~ ^[A-Za-z][A-Za-z0-9]*$ ]] || die "bad setting name in the release settings"
    compose exec -T -u www-data -w /var/www/html crm-app php bin/command config:set "$name" "$value" --type="$kind" </dev/null \
        || die "config:set $name failed"
    known=$(compose exec -T -u www-data -w /var/www/html crm-app php -r "$(known_setting_php "$name")" </dev/null)
    got=$(compose exec -T -u www-data -w /var/www/html crm-app php -r "$(stored_setting_php "$name")" </dev/null)
    check_setting_value "$name" "$expect" "$got" "$known"
    echo "setting $name: $got"
done <<< "$rows"
compose exec -T -u www-data -w /var/www/html crm-app php bin/command clear-cache </dev/null >/dev/null
# CRM-AUDIT: the application log settings (90 daily files, no trace, no SQL text) travel with the release too; the
# check also reads each container's log size bound back.
python3 -I -B "$here/log_retention.py" apply "$1" || die "log settings could not be applied"
python3 -I -B "$here/log_retention.py" check "$1" || die "log retention and bounds check failed"
echo "release settings applied and read back"
