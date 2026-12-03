"""Minimal EspoCRM REST API client (Python standard library only).

HTTP goes through an injectable transport so callers can be unit-tested with
no network. Tooling signs in only as a named non-human account (CRM-ACC-001B
item 9): CRM_TOOL_USERNAME names it and CRM_TOOL_SECRET_FILE names the private
file that holds its secret; no human administrator's password is read here, and
nothing is written anywhere by this module.
"""

import base64
import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request

import totp

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
# The one list of the named non-human accounts: the application's own metadata, so that the host-only sign-in
# rule (ToolingAccountSources) and the tooling read the same names.
TOOLING_ACCOUNTS_FILE = os.path.join(REPO, "custom", "Espo", "Custom", "Resources", "metadata", "app",
                                     "toolingAccounts.json")

ENV_BASE_URL = "CRM_BASE_URL"
ENV_USERNAME = "CRM_TOOL_USERNAME"
ENV_SECRET_FILE = "CRM_TOOL_SECRET_FILE"
# Accepted forms of a secret file: the secret alone on one line, or the key file the access provisioning writes.
KEY_LINE_NAMES = ("CRM_IMPORT_API_KEY", "CRM_TOOL_SECRET")
# The authenticator secret of an administrator tooling account, on its own line of the same private file.
TOTP_LINE_NAME = "CRM_TOOL_TOTP_SECRET"

PAGE_SIZE = 200  # EspoCRM's default recordListMaxSizeLimit


class ConfigError(RuntimeError):
    """Required configuration is missing or invalid."""


class ApiError(RuntimeError):
    def __init__(self, method, path, status, body):
        self.method = method
        self.path = path
        self.status = status
        self.body = body
        super().__init__(f"{method} {path} -> HTTP {status}")


class UrllibTransport:
    """Real transport. Returns (status, body_bytes) for any HTTP status."""

    def __init__(self, timeout=30):
        self.timeout = timeout

    def request(self, method, url, headers, body):
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()


def tooling_accounts(path=None):
    """{name: {kind, role, purpose, controls}} of the named non-human tooling accounts."""
    try:
        with open(path or TOOLING_ACCOUNTS_FILE, encoding="utf-8") as fh:
            accounts = json.load(fh)
    except (OSError, ValueError) as err:
        raise ConfigError(f"the list of tooling accounts cannot be read: {err}") from None
    if not isinstance(accounts, dict) or not accounts or any(
            not isinstance(v, dict) or v.get("kind") not in ("admin", "api") for v in accounts.values()):
        raise ConfigError("the list of tooling accounts is malformed")
    return accounts


def secret_file_problem(path, repo=None):
    """Why a file may not hold a tooling secret, or None: it must be an absolute path to a regular file (no
    link) that only its owner can use, owned by the invoking user, and outside the repository checkout."""
    repo = os.path.realpath(repo or REPO)
    if not isinstance(path, str) or not os.path.isabs(path):
        return "the secret file must be an absolute path"
    try:
        info = os.lstat(path)
    except OSError:
        return "the secret file does not exist"
    if not stat.S_ISREG(info.st_mode):
        return "the secret file must be a regular file, not a link"
    if info.st_mode & 0o077:
        return "the secret file must not be readable or writable by group or others (mode 0600)"
    if info.st_uid != os.getuid():
        return "the secret file must belong to the invoking user"
    real = os.path.realpath(path)
    if real == repo or real.startswith(repo + os.sep):
        return "the secret file must be outside the repository checkout"
    return None


class ToolSecret(str):
    """A tooling secret: the text is the account's password or API key. For an administrator tooling account that
    has an authenticator enrolled it also carries the authenticator's secret (attribute totp_secret), so that
    EspoClient can send the code the platform asks for at every sign-in. Never print or log either."""

    totp_secret = None

    def __new__(cls, value, totp_secret=None):
        obj = super().__new__(cls, value)
        obj.totp_secret = totp_secret
        return obj


def read_secret(path):
    """The secret held in a private file (see secret_file_problem), never anything else. A file made by the
    tooling account bootstrap holds the password and the authenticator secret, one per line."""
    problem = secret_file_problem(path)
    if problem:
        raise ConfigError(problem)
    with open(path, encoding="utf-8") as fh:
        lines = [line.rstrip("\n") for line in fh.read().splitlines() if line.strip()]
    totp_secret = None
    if len(lines) == 1 and "=" not in lines[0]:
        secret = lines[0]
    else:
        values = [line.split("=", 1)[1] for line in lines if line.split("=", 1)[0] in KEY_LINE_NAMES and "=" in line]
        secret = values[0] if len(values) == 1 else ""
        totp_values = [line.split("=", 1)[1] for line in lines if line.startswith(TOTP_LINE_NAME + "=")]
        if len(totp_values) > 1:
            raise ConfigError("the secret file holds more than one authenticator secret")
        totp_secret = totp_values[0] if totp_values else None
    if not secret:
        raise ConfigError("the secret file holds no secret in an accepted form")
    return ToolSecret(secret, totp_secret)


def credentials_from_env(environ=None, accounts_path=None):
    """(account name, secret) of the named non-human tooling account the environment names. Refuses any name that
    is not on the list, so that no human administrator's credentials are used by tooling."""
    environ = os.environ if environ is None else environ
    username = environ.get(ENV_USERNAME, "")
    path = environ.get(ENV_SECRET_FILE, "")
    if not username or not path:
        raise ConfigError(
            f"{ENV_USERNAME} and {ENV_SECRET_FILE} must be set in the environment (a named tooling account "
            "and the private file that holds its secret)"
        )
    if username not in tooling_accounts(accounts_path):
        raise ConfigError(f"{username!r} is not a named tooling account; tooling does not sign in as a person")
    return username, read_secret(path)


def validate_base_url(base_url):
    if not base_url:
        raise ConfigError(f"a base URL is required (--base-url or {ENV_BASE_URL})")
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ConfigError(f"base URL must be http(s)://host[:port], got {base_url!r}")
    return base_url.rstrip("/")


def is_api_account(username):
    """True for a named tooling account of the API kind (it signs in with an API key)."""
    try:
        account = tooling_accounts().get(username)
    except ConfigError:
        return False
    return bool(account) and account["kind"] == "api"


class EspoClient:
    def __init__(self, base_url, username, password, transport=None, totp_secret=None):
        self.base_url = validate_base_url(base_url)
        self._headers = {"Accept": "application/json", "Content-Type": "application/json"}
        self._totp_secret = totp_secret or getattr(password, "totp_secret", None)
        if is_api_account(username):
            self._headers["X-Api-Key"] = password  # an API account signs in with its key, not a password
        else:
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            self._headers["Espo-Authorization"] = token
        self.transport = transport or UrllibTransport()

    def call(self, method, path, params=None, data=None, extra_headers=None):
        url = f"{self.base_url}/api/v1/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = dict(self._headers)
        if self._totp_secret:
            # The platform asks for the code at every password sign-in of an account with an authenticator.
            headers["Espo-Authorization-Code"] = totp.code(self._totp_secret)
        if extra_headers:
            headers.update(extra_headers)
        body = None if data is None else json.dumps(data).encode("utf-8")
        status, raw = self.transport.request(method, url, headers, body)
        if not 200 <= status < 300:
            raise ApiError(method, path, status, raw[:500] if raw else b"")
        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))

    def create(self, entity_type, data, extra_headers=None):
        return self.call("POST", entity_type, data=data, extra_headers=extra_headers)

    def delete(self, entity_type, record_id):
        return self.call("DELETE", f"{entity_type}/{record_id}")

    def list_page(self, path, params=None, offset=0, max_size=PAGE_SIZE):
        query = dict(params or {})
        query.update({"offset": offset, "maxSize": max_size})
        return self.call("GET", path, params=query)

    def list_all(self, path, params=None):
        """Every record of a list endpoint, paged by id; fails if incomplete."""
        query = {"orderBy": "id", "order": "asc"}
        query.update(params or {})
        seen = {}
        offset = 0
        total = None
        while True:
            page = self.list_page(path, query, offset=offset)
            total = page.get("total", total)
            rows = page.get("list", [])
            for row in rows:
                seen[row["id"]] = row
            offset += len(rows)
            if not rows or (isinstance(total, int) and total >= 0 and offset >= total):
                break
        records = list(seen.values())
        if isinstance(total, int) and total >= 0 and len(records) != total:
            raise ApiError("GET", path, 0, f"paged {len(records)} of {total}".encode())
        return records


def where_params(conditions):
    """Encode [(type, attribute, value), ...] as EspoCRM where[] query params."""
    params = {}
    for i, (kind, attribute, value) in enumerate(conditions):
        params[f"where[{i}][type]"] = kind
        params[f"where[{i}][attribute]"] = attribute
        if value is not None:
            params[f"where[{i}][value]"] = value
    return params
