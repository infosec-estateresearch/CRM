# crm-beta (CRM-007)

crm-beta is the first environment that holds customer data. It is installed only from a verified release bundle ([RELEASE.md](RELEASE.md)) by `scripts/deploy_release.sh`, as root, at the operator stage. It is never seeded with synthetic data.

## Architecture

```
PO's HAProxy (TLS for <CRM_BETA_HOSTNAME>)
      │  HTTP, from CRM_BETA_UPSTREAM_SOURCES only
      ▼
crm-beta-edge  (HAProxy, host network, binds CRM_BETA_BIND_IP:CRM_BETA_PORT, 403 for anyone else)
      │  HTTP to 127.0.0.1:CRM_BETA_APP_PORT
      ▼
crm-app  (EspoCRM; publishes only 127.0.0.1:CRM_BETA_APP_PORT)  ── crm-beta-net ──  crm-db, crm-daemon (publish nothing)
```

- **Compose project `crm-beta`** (`deploy/beta/compose.json`) is separate from `crm-dev`:
  - its own network `crm-beta-net`;
  - runtime `/srv/CRM/runtime/beta` (root, `0700`). It is a constant: a `CRM_RUNTIME_DIR` naming any other directory is refused. The only seam is for the unit tests: `CRM_TEST_ROOT`, honoured only when it is an existing canonical directory under `/tmp`, makes it `$CRM_TEST_ROOT/beta`. Dev is unchanged;
  - env file `/srv/CRM/runtime/beta/env` (root, `0600`). The names are in `deploy/beta/env.example`, which has no values.
- **crm-app** publishes only `127.0.0.1:${CRM_BETA_APP_PORT}`. `crm-db` and `crm-daemon` publish nothing.
- **crm-beta-edge** is HAProxy, pinned by digest (`haproxy@sha256:1c3568e5…`, registered in `security/EXTERNAL_CODE_REGISTER.yaml`).
  - It runs with `network_mode: host`, so `src` is the real peer, as user `haproxy`, with `read_only`, `cap_drop: [ALL]` and `no-new-privileges`.
  - It binds only `${CRM_BETA_BIND_IP}:${CRM_BETA_PORT}` and admits only `${CRM_BETA_UPSTREAM_SOURCES}`. Everyone else gets 403.
- **Edge configuration** is rendered from `deploy/beta/edge/haproxy.cfg.tmpl` by `scripts/check_access.py beta --render` into `/srv/CRM/runtime/beta/edge/haproxy.cfg`. Rendering is fail-closed. It refuses unless:
  - the sources are 1–4 RFC 1918 /32s;
  - the bind address is RFC 1918 (never `0.0.0.0`);
  - the ports are 1024–65535 and not 8180;
  - the hostname is a strict DNS name;
  - `CRM_SITE_URL` is exactly `https://<CRM_BETA_HOSTNAME>`;
  - the rendered text passes the edge policy.

  `scripts/check_access.py beta` without `--render` (run by every script that can start or recreate a service) also refuses unless the on-disk `haproxy.cfg` is byte for byte the one rendered from the env file. A missing, symlinked or different file fails closed. `scripts/up.sh beta` re-renders it instead, and if it changed, force-recreates `crm-beta-edge` after `up` (the edge bind-mounts that single file, so a running edge would keep the old one).
- **Compose allowlist.** `check_access.py beta` refuses any key in `deploy/beta/compose.json` that the shipped file does not use. Services may have `image`, `environment`, `healthcheck`, `networks`, `ports`, `restart`, `volumes`, `depends_on`, `entrypoint` and `command`. `crm-beta-edge` may also have `cap_drop`, `read_only`, `security_opt`, `user` and `network_mode` (`host` only). The top level may have `name`, `services` and `networks`. Every `image` must be `name[:tag]@sha256:<64 hex>`. A top-level network may be only `{}`, `{"driver": "bridge"}`, `{"internal": true}` or a combination of those (CRM-007R): `driver_opts` (for example a routed bridge), `ipam`, any other driver (macvlan, ipvlan, ...) and any other key are refused.

### HTTPS and the trust boundary

TLS ends at the PO's HAProxy. EspoCRM must still generate `https://` links, so `deploy/beta/apache/crm-proxy.conf` sets `SetEnv HTTPS on` for **every** request and runs `RequestHeader unset X-Forwarded-Proto`. No client can choose the scheme.

- **The boundary: anything on the host's loopback is trusted.** crm-app publishes only on `127.0.0.1`, and only the edge connects to that port. Any process on the host that can reach `127.0.0.1:${CRM_BETA_APP_PORT}` talks to EspoCRM as if over HTTPS. Do not run anything on the beta host that you would not let do that.
- **Why the peer address is not used.** With Docker's userland proxy, Apache sees the bridge gateway, not loopback, as the peer. A peer-based test cannot tell the edge apart from anything else, so none is used and no subnet is pinned.
- **Modules.** `SetEnv` needs `mod_env` and `RequestHeader` needs `mod_headers`. The conf loads each one only if the image has not already enabled it (`<IfModule !env_module>` / `<IfModule !headers_module>` around `LoadModule`). If a module file is missing, Apache does not start and the deploy fails.
- **Enforcement.** `scripts/check_access.py beta` refuses a `crm-proxy.conf` that makes HTTPS conditional, keeps or sets `X-Forwarded-Proto`, or adds any other directive.
- The edge does not set `X-Forwarded-Proto` (Apache discards it anyway). It still deletes `X-Forwarded-For` from untrusted sources and appends the peer with `option forwardfor`.

## HAProxy upstream contract (configured by the PO)

- Terminate TLS for `<CRM_BETA_HOSTNAME>`.
- Forward plain HTTP to `<CRM_BETA_BIND_IP>:<CRM_BETA_PORT>`, from an address listed in `CRM_BETA_UPSTREAM_SOURCES` (each one a `/32`; at most 4).
- Send `X-Forwarded-For`. The edge keeps it only from trusted sources, deletes it from anyone else, and appends the upstream's own address.
- Keep the `Host` header as `<CRM_BETA_HOSTNAME>`.
- Health checks must come from a listed source too. Any other source gets 403.
- **Placeholders (documentation values only; the real values are RFC 1918 and live only in the runtime env file):**

  | Name | Placeholder |
  |---|---|
  | `CRM_BETA_BIND_IP` | `192.0.2.10` |
  | `CRM_BETA_PORT` | `8443` |
  | `CRM_BETA_UPSTREAM_SOURCES` | `192.0.2.20/32` |
  | `CRM_BETA_HOSTNAME` | `crm-beta.example.invalid` |
  | `CRM_SITE_URL` | `https://crm-beta.example.invalid` |
  | `CRM_BETA_APP_PORT` | `8280` |

  (`192.0.2.0/24` is a documentation range and would be refused by the check. That is deliberate.)

## Operator steps (as root)

1. **Prepare a clean runtime.** "Clean" means the runtime holds only the operator's env file, owned by root with mode `0600`. `deploy_release.sh` refuses any other entry unless `--upgrade` is given. Files the scripts create after a deploy, such as `service_identities.json` (UAT mode, `provision_users.py --service-identity`), are such entries; they are never created before the first deploy.
   ```sh
   install -d -m 0700 -o root -g root /srv/CRM/runtime/beta
   install -m 0600 -o root -g root /dev/null /srv/CRM/runtime/beta/env
   # Fill in every name in deploy/beta/env.example. Generate each secret on the host.
   # CRM_DB_DIR etc. are exactly /srv/CRM/runtime/beta/{db,data,custom,client/custom}.
   ```
2. **Get and verify the bundle** ([RELEASE.md](RELEASE.md)). Note its sha256 from the build host.
3. **Deploy.** Credentials are exported only in this subshell. `deploy_release.sh` strips every env-file name before it runs `up.sh` and `deploy_custom.sh`, which refuse to run with one set.
   ```sh
   ( export CRM_TOOL_USERNAME=... CRM_TOOL_SECRET_FILE=...          # the administrator tooling account er-tooling and its private secret file (docs/ACCESS.md §9)
     export CRM_PROVISION_KEY_FILE=/root/crm-beta-import-key.env   # must not exist yet
     scripts/deploy_release.sh beta crm-release-<short>.tar.gz --sha256 <hex> )
   ```
   In order, the deploy:
   - verifies the bundle;
   - refuses a non-clean runtime;
   - unpacks to `/srv/CRM/deploy/<short>`, root-owned and read-only. The deploy root `/srv/CRM/deploy` is a constant (a `CRM_DEPLOY_ROOT` naming anything else is refused; the unit tests' only seam is `$CRM_TEST_ROOT/deploy` under `/tmp`). The deploy root, and on `--upgrade` an existing `<short>` directory before it is re-checked, must be owned by uid 0 and not group- or other-writable;
   - creates `db`, `data`, `custom`, `client/custom` and `backups` (`0700`);
   - renders the edge config;
   - runs `up.sh beta` and `deploy_custom.sh beta`;
   - sets `siteUrl` (`config:set ... --type=string`) and `phoneNumberInternational=false` (`config:set ... --type=bool`; `config:set` defaults to `--type=string`, which would store the string `'false'`), then reads `phoneNumberInternational` back with `php -r` + `var_export`. Only the PHP boolean `false` passes; the string `'false'` fails;
   - sets the four retention settings of `config/release-settings.json` (CRM-IDINT-001R: `cleanupDeletedRecords` off, `cleanupAudit` off, `cleanupActionHistoryPeriod` 6 months, `cleanupAuthLogPeriod` 13 months) with `config:set`, each with its type, and reads each back from `data/config.php`; a name EspoCRM neither defines (`defaults/config.php`) nor reads (`cleanupAuthLogPeriod` is read by the cleanup job only), or a value that does not read back exactly, fails the deploy;
   - provisions the CRM-003 teams, roles and `ER Import` API user;
   - runs the beta-safe acceptance suite;
   - writes the sanitised `deploy-report-<stamp>.json` (`0600`).

   **Provisioning and acceptance are mandatory (CRM-007R).** The deploy refuses to start, before step 1, unless `CRM_TOOL_USERNAME`, `CRM_TOOL_SECRET_FILE` and `CRM_PROVISION_KEY_FILE` (a file that does not exist yet) are set; with `--upgrade`, or whenever it is set, `CRM_BETA_SAFE_KEY_FILE` must name an existing key file. There is no skip: the report is written only when provisioning is `done` and acceptance `passed`. The base URL is not an input: the deploy uses `http://127.0.0.1:<CRM_BETA_APP_PORT>` read from the checked env file (`check_access.py beta --base-url`) and ignores any `CRM_BASE_URL` in the environment.
4. **Upgrade.** Add `--upgrade`. The `ER Import` user already exists, so no new key file is written. Point the suite at the existing key with `CRM_BETA_SAFE_KEY_FILE=/root/crm-beta-import-key.env`.
5. **Named users** come from `crm-load users` and `scripts/provision_users.py beta` (CRM-003, [ACCESS.md](ACCESS.md)).

### Beta-safe acceptance suite

`tests/acceptance/test_beta_safe.py` makes **GET requests only**. `tests/unit/test_beta.py` enforces this: it runs the suite against a fake, asserts that only GETs are sent, and statically checks the source.

- It reads `CRM_BASE_URL` and an API key from the file named by `CRM_BETA_SAFE_KEY_FILE`:
  - the file must be a regular file, not a symlink, with no group or other permission bits;
  - it holds exactly one `CRM_IMPORT_API_KEY=` or `CRM_LOAD_API_KEY=` line;
  - the key never comes from the command line.
- The role check alone reads as the EspoCRM admin (CRM-009-G). `Role` is an administration entity: no ACL role can grant an API-key user read on it (the key gets 401/403).
  - The credentials come from `CRM_TOOL_USERNAME` and `CRM_TOOL_SECRET_FILE` in the environment; `deploy_release.sh` requires them and passes them to the suite through the environment.
  - If either is missing, the role check **fails**; it never skips.
  - The admin reader sends GET only, and only to `Role`. The credentials are never printed, logged, put in argv or kept after the role check.
  - Every other check uses the API key.
- It checks:
  - the API answers;
  - every role in `config/access/roles.json` exists (as the admin);
  - `phoneNumberInternational` is JSON `false`;
  - `siteUrl` is `https://…`;
  - no Account name contains the synthetic marker `SENTINEL-7f3a`, reported as a count only.

Run it by hand. Name the administrator tooling account and its private secret file first (no password is typed or exported).
```sh
export CRM_TOOL_USERNAME=er-tooling CRM_TOOL_SECRET_FILE=/root/crm-access/er-tooling.secret   # docs/ACCESS.md §9
CRM_BASE_URL=http://127.0.0.1:<CRM_BETA_APP_PORT> CRM_BETA_SAFE_KEY_FILE=/root/crm-beta-import-key.env \
  python3 -B -m unittest discover -s tests/acceptance -p test_beta_safe.py -v
unset CRM_TOOL_USERNAME CRM_TOOL_SECRET_FILE
```
`deploy_release.sh` treats a skipped suite as a failure.

## Access control

Named users and roles are provisioned by `scripts/provision_access.py beta` and `scripts/provision_users.py beta` (CRM-003), with the same code and rules as dev.

The base URL (`--base-url` or `CRM_BASE_URL`) is pinned to the target (CRM-007R), so a dev URL cannot provision beta or the reverse. It is refused, before any request, unless it is exactly:
- **beta:** `http://127.0.0.1:<CRM_BETA_APP_PORT>`, the port read from `/srv/CRM/runtime/beta/env`;
- **dev:** `http://<CRM_BIND_IP>:8180`, read from the dev env file (`$CRM_RUNTIME_DIR/env`, default `/srv/CRM/runtime/dev/env`), with `CRM_BIND_IP` validated as by `check_access.py dev`. `http://127.0.0.1:8180` is no longer accepted for dev. Beta is never seeded: `seed_synthetic.py` refuses https URLs, any port other than 8180, and `CRM_TARGET` set to anything but dev.

## Backup and restore

- **Backup.** `scripts/backup.sh beta` writes `/srv/CRM/runtime/beta/backups/crm-beta-<stamp>/` with umask 077 (directories `0700`, files `0600`). Each backup holds a database dump, `data/`, `custom/`, `client/custom/`, a `TARGET` marker (one line: `beta`, or `dev` for dev) and `SHA256SUMS`, which covers the marker too.
- **Backups are bound to their environment (CRM-007R).** The backup directory is the constant `$CRM_RUNTIME_DIR/backups` for both targets; `backup.sh`, `restore.sh` and `export.sh` refuse to run (exit 2) when `CRM_BACKUP_DIR` is set to anything else. `restore.sh <target>` (and `--restoretest`) accepts only a backup that sits directly under that target's backup directory, is named `crm-<target>-<UTC stamp>`, is not a symlink, passes `SHA256SUMS`, and whose checksummed `TARGET` marker is exactly the target. Anything else, including a backup of the other environment, is refused before any docker call.
- **Legacy dev backups.** Dev backups taken before CRM-007R have no marker. For **dev only**, such a backup is accepted when it is named `crm-dev-<stamp>` with a stamp strictly earlier than the cut-over `20261111T000000Z`, sits directly under the dev backups directory and the operator passes `--legacy-unmarked`: `scripts/restore.sh dev --legacy-unmarked crm-dev-<stamp>`. A backup that has a marker is always checked, flag or not. **Beta never accepts a backup without the marker.**
- **Export (CRM-007R).** `scripts/export.sh <target> [export-<name>]` writes only to a new directory directly under that target's backup directory: `export-<UTC stamp>`, or the optional bare name, which must match `export-[A-Za-z0-9._-]+` (no path, no `..`). An existing directory or symlink of that name is refused. The base URL must be exactly the target's own, as `scripts/check_access.py <target> --base-url` reads it from the target's env file: `export.sh beta` needs `CRM_BASE_URL` set to exactly `http://127.0.0.1:<CRM_BETA_APP_PORT>` (that file must set `CRM_BETA_APP_PORT` exactly once); `export.sh dev` uses `http://<CRM_BIND_IP>:8180` and refuses any other `CRM_BASE_URL`. Everything is refused before any request; `export_csv.py` checks the URL and output directory again.
- **Restore.** `scripts/restore.sh beta <name>` restores into crm-beta. The current directories are moved aside to `<dir>.replaced-<stamp>`, not deleted.
- **Restore test.** `scripts/restore.sh beta --restoretest <name>` proves a backup restores without touching crm-beta:
  - **Before anything else** it:
    - verifies `SHA256SUMS` and completeness;
    - refuses unless the throwaway project is `crm-beta-restoretest`, with Compose file `deploy/beta/restoretest/compose.json`;
    - runs the isolation policy `check_access.py restoretest`: one `crm-db`, no published or exposed port, no bind mount, its own project-scoped volume (driver `local` only) and internal network (only `driver: bridge` and `internal: true`, as for beta). Like beta's it is an allowlist (CRM-007R r3): top level only `name`, `services`, `networks`, `volumes` (so `include`, `x-*`, `secrets`, `configs` are refused); `crm-db` only `image` (`mariadb:<tag>@sha256:<64 hex>`), `environment`, `volumes`, `networks`, `healthcheck`; its one mount only `type: volume`, `source`, `target` (no `bind`/`volume`/`subpath`/`propagation` options);
    - requires the runtime's parent to be exactly `/srv/CRM/runtime` (a test-only override is allowed only under `/tmp`), and refuses if it already exists.
  - **Then** it:
    - unpacks the file archives into that runtime;
    - loads the dump into the throwaway `crm-db` with a generated root password, kept in a `0600` file there and never printed;
    - prints fingerprints: live row counts for `account`, `contact`, `opportunity`, `call`, `meeting`, `task`, `email`, `user`, `team`, `role`, plus the file counts of `data`, `custom` and `client/custom`.
  - **Teardown.** It always tears down, also on failure: `docker compose -p crm-beta-restoretest … down -v` and removal of `/srv/CRM/runtime/beta-restoretest`. Nothing in it calls the `crm-beta` or `crm-dev` project.
  - **Leftovers.** If a killed run leaves the directory behind, run `docker compose -p crm-beta-restoretest -f deploy/beta/restoretest/compose.json down -v` and remove the directory, then re-run.
  - **Result.** If any table count is missing (the query failed), the run still tears down, then exits non-zero.
  - **Limit.** It restores the database and the files and counts them. It does not boot EspoCRM on the restored data.
- **Not in backups: `service_identities.json`.** Backups do not include `/srv/CRM/runtime/beta/service_identities.json` (the sticky service identities, CRM-009; see UAT mode below). Root must keep a copy of it. After rebuilding a runtime (or restoring onto a new one), put the copy back at that path, owned by root, mode `0600`, **before any `provision_users.py` run**. Otherwise the next run treats those users as ordinary users: one marked active in the input is activated, and `--reset` is no longer refused for it.
- **Retention.** Retention follows [MIGRATION-DATA-HANDLING.md §4](MIGRATION-DATA-HANDLING.md). Nothing prunes backups automatically; remove old `crm-beta-<stamp>/` directories by hand.

### Backup timer (operator-installed, with PO consent)

`deploy/beta/systemd/crm-beta-backup@.service` and `crm-beta-backup@.timer` are **templates**. Nothing in the repository installs them.

- **Instance name.** It is the 12-hex short commit of the deployed release. The service runs `/srv/CRM/deploy/<short>/scripts/backup.sh beta` as root, with `UMask=0077`, `NoNewPrivileges` and `ProtectSystem=full`, at 02:30 daily (`Persistent=true`, up to 15 minutes of random delay).
- **No environment.** The units set no environment: `backup.sh` refuses to run if an env-file name is set.

```sh
install -m 0644 -o root -g root /srv/CRM/deploy/<short>/deploy/beta/systemd/crm-beta-backup@.service \
    /srv/CRM/deploy/<short>/deploy/beta/systemd/crm-beta-backup@.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now crm-beta-backup@<short>.timer
systemctl list-timers 'crm-beta-backup@*'
# After an upgrade to <new>: disable the old instance, enable the new one.
systemctl disable --now crm-beta-backup@<short>.timer && systemctl enable --now crm-beta-backup@<new>.timer
```

## UAT mode (CRM-009)

crm-beta is a temporary, internal, single-tester UAT environment. With `CRM_BETA_MODE=uat` in `/srv/CRM/runtime/beta/env` it is reached **directly over plain HTTP on the LAN**: no PO HAProxy, no TLS, no public hostname. Production mode (`CRM_BETA_MODE` absent, empty or `production`) stays the default and is unchanged. Any other value is refused by `scripts/check_access.py beta`.

What changes in UAT mode:
- `CRM_BETA_HOSTNAME` must be empty or absent.
- `CRM_SITE_URL` must be exactly `http://<CRM_BETA_BIND_IP>:<CRM_BETA_PORT>` (an optional trailing `/`).
- `CRM_BETA_UPSTREAM_SOURCES` holds 1-4 space-separated RFC 1918 **networks** `a.b.c.d/N`, N from 16 to 32, with no host bits set: the authorised LAN sources. For example `<lan-network>/<N> <second-lan-network>/<N>` (placeholders: use the LAN's real networks only in the env file, never in the repository). No entry may overlap **172.16.0.0/12** (Docker's default bridge pool, which holds the crm-beta network, whose subnet Docker assigns) or any subnet in `deploy/compose.json` (crm-dev). The edge runs on the host network, so a source overlapping a bridge would admit traffic from containers. Documentation addresses such as 192.0.2.0/24 are not RFC 1918 and are refused. Docker can also take bridge subnets from 192.168.0.0/16 once its 172 pool is exhausted; check `docker network ls` and `docker network inspect` on the host before choosing a 192.168 source.
- crm-app's Apache does **not** set `HTTPS on`, so EspoCRM builds `http://` redirects and non-secure cookies. It still removes `X-Forwarded-Proto` before EspoCRM sees it, so no client can choose the scheme. The file is `deploy/beta/apache/crm-proxy-uat.conf`.
- `deploy_release.sh` prints the mode (never an address), and the beta-safe suite expects an `http://<LAN address>:<port>` siteUrl instead of https.
- The success line of `check_access.py beta` names the mode in both modes, for example `beta access settings OK (production mode): ...` or `... (uat mode): ...`. In production this is the only visible difference from before CRM-009 (accepted by the PL); the checks themselves are unchanged. The edge wildcard check is the CRM-007 one in production (any `0.0.0.0`, `::` or `*:` text on any line is refused). In UAT mode it is the same on every line except the single `acl trusted_upstream src …` line, whose networks may contain the text `0.0.0.0` (for example a 10.0.0.0/16 network); that line is checked by parsing each address instead (quotes stripped; `0.0.0.0` and `::` in any spelling, including `0`, `0x0`, with or without `/N` or any `:port`, and `*` are refused).

What does not change: the bind IP rules (one RFC 1918 unicast address, never 0.0.0.0), the ports, crm-app publishing only `127.0.0.1:<CRM_BETA_APP_PORT>`, the edge template and its policy (every other source gets 403 in both modes), siteUrl set from `CRM_SITE_URL` on every deploy, the env-file name checks and every other guard.

How the scheme policy file is chosen (fail closed). `deploy/beta/compose.json` mounts `./apache/crm-proxy${CRM_BETA_MODE:+-${CRM_BETA_MODE}}.conf` from the verified, read-only release directory. Compose resolves it from the env file: absent or empty gives `crm-proxy.conf` (as before), `production` gives `crm-proxy-production.conf` (which the check requires to be byte for byte `crm-proxy.conf`) and `uat` gives `crm-proxy-uat.conf`. `check_access.py beta` checks the file the mode resolves to against that mode's policy, refuses every other mode value and refuses any other Apache mount, so no mode mounts an unchecked file. A mode change changes the resolved source, so `up.sh beta` recreates crm-app. Compose warns that `CRM_BETA_MODE` is not set when the name is absent; set `CRM_BETA_MODE=` (empty) to silence it.

Risks accepted by the PO for UAT:
- **Plain HTTP on the LAN.** Logins, session cookies and record data cross the LAN unencrypted and can be read by anyone who can capture traffic on the allowed networks.
- **Temporary passwords.** Every new account gets its own generated temporary password and is restricted until it has enrolled an authenticator and chosen its own password ([ACCESS.md](ACCESS.md) section 4). There is no common password: the CRM-009 option was removed by CRM-ACC-001C. A temporary password crosses the LAN in the clear on first sign-in while UAT runs over plain HTTP, so use the account promptly and hand it over individually.
- **Service identities are sticky.** Every `provision_users.py --service-identity <sfId>` is recorded in `/srv/CRM/runtime/beta/service_identities.json` (outside Git: sfIds are never in the repository; root, `0600`, a regular file, never followed through a symlink), and every later run keeps those users inactive with no usable password and refuses `--reset` for them, whatever the flags say ([ACCESS.md](ACCESS.md)). There is no flag to remove one: removing one is a manual edit of that file by root. The file is created only after a deploy (only in a runtime holding the `db` directory `deploy_release.sh` makes), so it never makes a fresh runtime unclean; once it exists, a later `deploy_release.sh` needs `--upgrade`, like every other runtime entry. The file is written only after a run has succeeded, so a failed `--input` or `--reset` run stores nothing. **It is not in backups:** root must keep a copy and put it back (root, `0600`) on a rebuilt runtime before any `provision_users.py` run (see Backup and restore).
- **UAT records.** Records created during UAT have an empty `sfId`. `python3 scripts/uat_records.py beta [--list-ids NEW_FILE]` (read-only, admin credentials from the environment, pinned base URL) prints their counts per entity (Account, Contact, Opportunity, Task, Call, Meeting, Email) and optionally writes their ids to a new `0600` file. Firms and contacts are never deleted (CRM-IDINT-001): retire or supersede the UAT ones ([IDENTITY-INTEGRITY.md](IDENTITY-INTEGRITY.md)). Removing test records before identity genesis is decided in CRM-CUT-001, not here.

### Returning to production mode

1. **HTTPS.** Set `CRM_BETA_MODE=production` (or empty), set `CRM_BETA_HOSTNAME` to the TLS name the PO's HAProxy serves, `CRM_SITE_URL=https://<CRM_BETA_HOSTNAME>`, and `CRM_BETA_UPSTREAM_SOURCES` to the HAProxy /32s. Redeploy with `deploy_release.sh beta <bundle> --sha256 <hex> --upgrade` (or `scripts/up.sh beta`), which re-checks the settings, re-renders the edge and recreates crm-app with `crm-proxy.conf` (`SetEnv HTTPS on`).
2. **Unique passwords and the second factor.** Every account already has its own password and its own authenticator (ACCESS.md section 4); there is no common password to retire. Reset any account whose first sign-in is still pending with `provision_users.py beta --reset <sfId> --password-file <new file>`, handed over individually. Check with `--report-never-logged-in`.
3. **Activation controls.** Review which users are active and deactivate UAT-only accounts through the input file. Keep service identities and legacy shared identities inactive. Retire the UAT records `uat_records.py` reports (firms and contacts cannot be deleted, CRM-IDINT-001); their removal before the production migration is decided in CRM-CUT-001.

## Data handling

Customer data stays under the root-only runtime. Reports and script output carry no secrets, addresses or names.
