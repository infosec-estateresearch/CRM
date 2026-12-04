"""crm-sync command line (CRM-SYNC-001).

    crm-sync sources                list the synthetic snapshots under the sync snapshot base (no change anywhere)
    crm-sync process --once         publish the sources, then take and run ONE requested preview or confirmed apply
    crm-sync worker                 the same, repeatedly, for as long as the service runs (see below)

The administrator starts, reviews and confirms runs in the CRM (Admin > Salesforce Sync); this program is the host-side
processor that carries them out. It reads only sealed synthetic snapshots under CRM_SYNC_SNAPSHOT_BASE, speaks only to
the CRM's own address with the sync account (er-sync, read-only role), and never contacts Salesforce. Output is counts
and codes only.

``worker`` is what the Admin page relies on so that no one has to run a command: a loop that asks the CRM whether the
administrator has requested a run, and does that run. It starts nothing by itself, extracts nothing and has no
schedule: with nothing requested it only asks again after a pause. It takes no argument, runs one run at a time, and
exits (to be restarted by its service, after a pause) when the CRM keeps refusing it. Exit codes: 0 ok, 2 usage/config, 3 gate refused, 4 transport.
"""

import os
import sys
import time

from crm_load.api import EspoClient
from crm_load.errors import LoadError
from crm_load.log import Log

from .api import SyncApi
from .runner import Runner
from .transport import AppTransport

POLL_SECONDS = 3
PUBLISH_SECONDS = 30
BACKOFF_SECONDS = 15
DENIED_LIMIT = 8
WORKER_INSTANCE = "crm-sync-worker"


def _env():
    host, port, key = (os.environ.get(n) for n in ("CRM_SYNC_APP_HOST", "CRM_SYNC_APP_PORT", "CRM_SYNC_API_KEY"))
    if not host or not port or not key or not port.isdigit():
        raise LoadError("config_missing")
    out = {n: os.environ.get(n) for n in ("CRM_SYNC_SNAPSHOT_BASE", "CRM_SYNC_PLAN_BASE", "CRM_SYNC_REPO")}
    if not all(out.values()):
        raise LoadError("config_missing")
    return AppTransport(host, int(port), key), out


def work(runner, log, sleep=time.sleep, clock=time.monotonic, rounds=None):
    """The loop of the worker. It asks for work every few seconds and lists the sources every half minute. ``rounds``
    bounds it for tests. Repeated refusals from the CRM end it (the service restarts it after a pause)."""
    last_publish = None
    done = denied = 0
    while rounds is None or done < rounds:
        done += 1
        now = clock()
        publish = last_publish is None or now - last_publish >= PUBLISH_SECONDS
        outcome = runner.process_once(publish=publish)
        if publish:
            last_publish = now
        denied = denied + 1 if outcome == "denied" else 0
        if denied >= DENIED_LIMIT:
            log.event("worker_stopped", reason="denied")
            return 4                                     # the service waits, then starts it again
        if outcome == "idle":
            sleep(POLL_SECONDS)
        elif outcome == "denied":
            sleep(BACKOFF_SECONDS)
        elif outcome == "failed":
            sleep(1)
    return 0


def main(argv, sleep=time.sleep):
    log = Log()
    try:
        if len(argv) < 1 or argv[0] not in ("sources", "process", "worker") or (argv[0] == "process" and argv[1:] != ["--once"]) \
                or (argv[0] in ("sources", "worker") and len(argv) != 1):
            raise LoadError("usage")
        transport, env = _env()
        runner = Runner(SyncApi(transport, sleep=sleep), EspoClient(transport, sleep=sleep), env["CRM_SYNC_REPO"],
                        env["CRM_SYNC_SNAPSHOT_BASE"], env["CRM_SYNC_PLAN_BASE"],
                        os.environ.get("CRM_SYNC_INSTANCE", WORKER_INSTANCE if argv[0] == "worker" else "processor-1"), log)
        if argv[0] == "sources":
            rows = runner.describe_sources()
            for r in rows:
                log.event("source", eligible=r["eligible"], reason=r["reason"] or None, account_rows=r["counts"].get("account_rows"),
                          contact_rows=r["counts"].get("contact_rows"))
            return 0
        if argv[0] == "worker":
            sys.stdout.reconfigure(line_buffering=True)      # a service's journal should show each line when it happens
            log.event("worker_started")
            return work(runner, log, sleep)
        outcome = runner.process_once()
        log.event("done", outcome=outcome)
        return 0 if outcome in ("idle", "previewed", "applied") else 5
    except LoadError as exc:
        log.event("refused", code=exc.code)
        return exc.exit_code
