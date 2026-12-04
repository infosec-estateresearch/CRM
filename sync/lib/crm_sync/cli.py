"""crm-sync command line (CRM-SYNC-001).

    crm-sync sources                list the synthetic snapshots under the sync snapshot base (no change anywhere)
    crm-sync process --once         publish the sources, then take and run ONE requested preview or confirmed apply

The administrator starts, reviews and confirms runs in the CRM (Admin > Salesforce Sync); this program is the host-side
processor that carries them out. It reads only sealed synthetic snapshots under CRM_SYNC_SNAPSHOT_BASE, speaks only to
the CRM on 127.0.0.1 with the import account, and never contacts Salesforce. Output is counts and codes only.
Exit codes: 0 ok, 2 usage/config, 3 gate refused, 4 transport.
"""

import os
import sys
import time

from crm_load.api import EspoClient
from crm_load.errors import LoadError
from crm_load.log import Log
from crm_load.transport import LoopbackHttpTransport

from .api import SyncApi
from .runner import Runner


def _env():
    host, port, key = (os.environ.get(n) for n in ("CRM_LOAD_HOST", "CRM_LOAD_PORT", "CRM_LOAD_API_KEY"))
    if not host or not port or not key or not port.isdigit():
        raise LoadError("config_missing")
    out = {n: os.environ.get(n) for n in ("CRM_SYNC_SNAPSHOT_BASE", "CRM_SYNC_PLAN_BASE", "CRM_SYNC_REPO")}
    if not all(out.values()):
        raise LoadError("config_missing")
    return LoopbackHttpTransport(host, int(port), key), out


def main(argv, sleep=time.sleep):
    log = Log()
    try:
        if len(argv) < 1 or argv[0] not in ("sources", "process") or (argv[0] == "process" and argv[1:] != ["--once"]) \
                or (argv[0] == "sources" and len(argv) != 1):
            raise LoadError("usage")
        transport, env = _env()
        runner = Runner(SyncApi(transport, sleep=sleep), EspoClient(transport, sleep=sleep), env["CRM_SYNC_REPO"],
                        env["CRM_SYNC_SNAPSHOT_BASE"], env["CRM_SYNC_PLAN_BASE"],
                        os.environ.get("CRM_SYNC_INSTANCE", "processor-1"), log)
        if argv[0] == "sources":
            rows = runner.describe_sources()
            for r in rows:
                log.event("source", eligible=r["eligible"], reason=r["reason"] or None, account_rows=r["counts"].get("account_rows"),
                          contact_rows=r["counts"].get("contact_rows"))
            return 0
        outcome = runner.process_once()
        log.event("done", outcome=outcome)
        return 0 if outcome in ("idle", "previewed", "applied") else 5
    except LoadError as exc:
        log.event("refused", code=exc.code)
        return exc.exit_code
