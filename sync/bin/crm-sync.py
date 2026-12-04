"""crm-sync entry point (CRM-SYNC-001). Run as ``python3 -I -B sync/bin/crm-sync.py <command>``.

Like crm-load: isolated mode, no bytecode, and exactly two absolute library directories put on the path, this
program's own and the loader's (reused for the snapshot gate, the mapping and the REST client), each checked to be
the package that was imported.
"""

import os
import sys


def _bootstrap():
    if not (sys.flags.isolated and sys.flags.dont_write_bytecode):
        sys.stderr.write("crm-sync: must be run as python -I -B\n")
        raise SystemExit(2)
    here = os.path.realpath(__file__)
    sync_lib = os.path.join(os.path.dirname(os.path.dirname(here)), "lib")
    repo = os.path.dirname(os.path.dirname(os.path.dirname(here)))
    load_lib = os.path.join(repo, "load", "lib")
    for lib, pkg in ((load_lib, "crm_load"), (sync_lib, "crm_sync")):
        if not os.path.isfile(os.path.join(lib, pkg, "__init__.py")):
            sys.stderr.write("crm-sync: library directory not found\n")
            raise SystemExit(2)
    sys.path.insert(0, sync_lib)
    sys.path.insert(0, load_lib)
    import crm_load
    import crm_sync

    for module, lib, pkg in ((crm_load, load_lib, "crm_load"), (crm_sync, sync_lib, "crm_sync")):
        if os.path.dirname(os.path.realpath(module.__file__)) != os.path.join(os.path.realpath(lib), pkg):
            sys.stderr.write("crm-sync: package imported from an unexpected location\n")
            raise SystemExit(2)
    from crm_sync import cli

    return cli


if __name__ == "__main__":
    raise SystemExit(_bootstrap().main(sys.argv[1:]))
