"""A named tooling account and a private secret file for unit tests (CRM-ACC-001B item 9): what the tooling reads
instead of an administrator's password. Synthetic values only; the file is outside the repository and removed at exit."""

import atexit
import os
import shutil
import tempfile

SECRET = "unit-tool-secret-0123456789"
_DIR = tempfile.mkdtemp(prefix="crm-tooling-")
atexit.register(shutil.rmtree, _DIR, True)


def secret_file(secret=SECRET, mode=0o600):
    """A new file holding the secret, mode 0600 unless told otherwise; returns its path."""
    fd, path = tempfile.mkstemp(prefix="secret-", dir=_DIR)
    with os.fdopen(fd, "w") as fh:
        fh.write(secret + "\n")
    os.chmod(path, mode)
    return path


def tooling_env(account="er-tooling", secret=SECRET):
    return {"CRM_TOOL_USERNAME": account, "CRM_TOOL_SECRET_FILE": secret_file(secret)}
