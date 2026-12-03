#!/usr/bin/env python3
"""Log retention and bounds check (CRM-AUDIT).

The retention rules of the release (docs/LOGGING.md):

    business and identity audit   kept for the life of the record (cleanupAudit false: never aged out)
    sign-in log                   13 months   (cleanupAuthLogPeriod)
    user action history           6 months    (cleanupActionHistoryPeriod)
    application log files         90 days     (logger.rotation true: one file a day; logger.maxFileNumber >= 90)
    container logs                size-bounded: every service has a json-file log with max-size and max-file

and what must never be logged: logger.level is WARNING or ERROR (not DEBUG or INFO), no stack traces with arguments
(printTrace false), no SQL text (sql and sqlFailed false).

Usage:
    log_retention.py check [dev|beta]      read the running stack and the repository; exit 1 on any failure
    log_retention.py apply [dev]           set logger.maxFileNumber and the other logger values (dev only by default)
    log_retention.py static                check the repository's own files only (no stack needed)

The pure rule is `evaluate(facts)`: it takes plain facts and returns the failures, so a test can break each setting
and see the check fail. Standard library only. Prints no secret and no log content.
"""

import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SERVICES = ("crm-db", "crm-app", "crm-daemon")
MAX_BYTES = 100 * 1024 * 1024  # a service's log files may never be allowed to total more than 100 MiB
MIN_APP_LOG_FILES = 90
RELEASE_PERIODS = {"cleanupActionHistoryPeriod": "6 months", "cleanupAuthLogPeriod": "13 months"}
RELEASE_FLAGS = {"cleanupAudit": False, "cleanupDeletedRecords": False}
LOGGER_WANTED = {"rotation": True, "printTrace": False, "sql": False, "sqlFailed": False, "databaseHandler": False}
LEVELS_OK = ("WARNING", "ERROR", "CRITICAL", "ALERT", "EMERGENCY")
SIZE = re.compile(r"^([1-9][0-9]*)([kKmMgG])$")


def size_bytes(text):
    m = SIZE.match(str(text))
    if not m:
        return None
    return int(m.group(1)) * {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}[m.group(2).lower()]


def evaluate(facts):
    """The failures (a list of short sentences) for the facts:

    facts = {"release": {name: value}, "logger": {...}, "containers": {service: {"driver","max-size","max-file"}}}
    """
    bad = []
    release = facts.get("release") or {}
    for name, want in RELEASE_PERIODS.items():
        if release.get(name) != want:
            bad.append(f"{name} must be {want!r}, is {release.get(name)!r}")
    for name, want in RELEASE_FLAGS.items():
        if release.get(name) is not want:
            bad.append(f"{name} must be {want!r}, is {release.get(name)!r}")
    logger = facts.get("logger") or {}
    count = logger.get("maxFileNumber")
    if not (isinstance(count, int) and not isinstance(count, bool) and count >= MIN_APP_LOG_FILES):
        bad.append(f"logger.maxFileNumber must be at least {MIN_APP_LOG_FILES}, is {count!r}")
    for name, want in LOGGER_WANTED.items():
        if logger.get(name) is not want:
            bad.append(f"logger.{name} must be {want!r}, is {logger.get(name)!r}")
    if logger.get("level") not in LEVELS_OK:
        bad.append(f"logger.level must be one of {', '.join(LEVELS_OK)}, is {logger.get('level')!r}")
    containers = facts.get("containers") or {}
    for service in SERVICES:
        cfg = containers.get(service)
        if not isinstance(cfg, dict) or cfg.get("driver") != "json-file":
            bad.append(f"{service}: the log driver must be json-file with a size bound")
            continue
        size, files = size_bytes(cfg.get("max-size")), cfg.get("max-file")
        try:
            files = int(files)
        except (TypeError, ValueError):
            files = None
        if size is None or not files or files < 1:
            bad.append(f"{service}: max-size and max-file must both be set")
        elif size * files > MAX_BYTES:
            bad.append(f"{service}: max-size x max-file is more than {MAX_BYTES // 1024 // 1024} MiB")
    return bad


def compose_facts(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    out = {}
    for service, body in (doc.get("services") or {}).items():
        log = body.get("logging") or {}
        out[service] = {"driver": log.get("driver"), **(log.get("options") or {})}
    return out


def release_facts():
    with open(os.path.join(REPO, "config", "release-settings.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    return {item["name"]: item["value"] for item in doc["settings"]}


def run(*args, stdin=""):
    return subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=120)


PHP_READ = (
    '$c = include "/var/www/html/data/config-internal.php"; $d = include "/var/www/html/data/config.php"; '
    '$l = array_merge($c["logger"] ?? [], $d["logger"] ?? []); '
    'echo json_encode(["logger" => $l, "release" => ['
    '"cleanupActionHistoryPeriod" => $d["cleanupActionHistoryPeriod"] ?? $c["cleanupActionHistoryPeriod"] ?? null, '
    '"cleanupAuthLogPeriod" => $d["cleanupAuthLogPeriod"] ?? $c["cleanupAuthLogPeriod"] ?? null, '
    '"cleanupAudit" => $d["cleanupAudit"] ?? $c["cleanupAudit"] ?? null, '
    '"cleanupDeletedRecords" => $d["cleanupDeletedRecords"] ?? $c["cleanupDeletedRecords"] ?? null]]);'
)


def live_facts(target):
    app = f"crm-{target}-crm-app-1"
    got = run("docker", "exec", "-u", "www-data", app, "php", "-r", PHP_READ)
    if got.returncode != 0:
        raise RuntimeError("the application's settings could not be read")
    facts = json.loads(got.stdout)
    facts["containers"] = {}
    for service in SERVICES:
        info = run("docker", "inspect", f"crm-{target}-{service}-1", "--format", "{{json .HostConfig.LogConfig}}")
        if info.returncode != 0:
            raise RuntimeError(f"container {service} could not be inspected")
        cfg = json.loads(info.stdout)
        facts["containers"][service] = {"driver": cfg.get("Type"), **(cfg.get("Config") or {})}
    return facts


def apply_logger(target):
    app = f"crm-{target}-crm-app-1"
    values = {"maxFileNumber": ("int", str(MIN_APP_LOG_FILES)), "rotation": ("bool", "true"),
              "printTrace": ("bool", "false"), "sql": ("bool", "false"), "sqlFailed": ("bool", "false"),
              "databaseHandler": ("bool", "false"), "level": ("string", "WARNING")}
    for name, (kind, value) in values.items():
        done = run("docker", "exec", "-u", "www-data", "-w", "/var/www/html", app, "php", "bin/command", "config:set",
                   f"logger.{name}", value, f"--type={kind}")
        if done.returncode != 0:
            raise RuntimeError(f"config:set logger.{name} failed")
    run("docker", "exec", "-u", "www-data", "-w", "/var/www/html", app, "php", "bin/command", "clear-cache")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else "check"
    target = argv[1] if len(argv) > 1 else "dev"
    if mode not in ("check", "apply", "static") or target not in ("dev", "beta"):
        print("usage: log_retention.py check|apply|static [dev|beta]", file=sys.stderr)
        return 2
    if mode == "apply":
        if target != "dev":
            print("log_retention.py: apply is for the development stack only", file=sys.stderr)
            return 2
        apply_logger(target)
        print("logger settings applied")
        return 0
    if mode == "static":
        compose = os.path.join(REPO, "deploy", "compose.json" if target == "dev" else "beta/compose.json")
        facts = {"release": release_facts(), "logger": {"maxFileNumber": MIN_APP_LOG_FILES, **LOGGER_WANTED,
                                                          "level": "WARNING"},
                 "containers": compose_facts(compose)}
    else:
        facts = live_facts(target)
    failures = evaluate(facts)
    for line in failures:
        print("FAIL " + line)
    if not failures:
        print("log retention and bounds: ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
