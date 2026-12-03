"""Sign-in set-up of a human account through the application's own routes (CRM-ACC-001C).

A new or reset account may only change its password, enrol an authenticator application and sign out until it has
done both (Classes/Authentication/AccountGate.php). This module does exactly that, with the account's own temporary
password, over the routes the gate allows, so that tooling and the test suites can create synthetic accounts and
use them. It never prints a password, a code or a secret; callers hold them in memory or in a private file.
"""

import os
import secrets
import string
import sys
import tempfile

import crm_api
import totp

MIN_LENGTH = 14


class SetupError(RuntimeError):
    pass


def strong_password(length=20):
    """A password that meets the platform's strength settings (length, letters, numbers, both cases)."""
    if length < MIN_LENGTH:
        raise SetupError(f"a password needs at least {MIN_LENGTH} characters")
    pools = (string.ascii_lowercase, string.ascii_uppercase, string.digits)
    chars = [secrets.choice(pool) for pool in pools]
    chars += [secrets.choice(string.ascii_letters + string.digits) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def enrol(base_url, username, password, transport=None, persist=None):
    """Enrol an authenticator for the account with its current password. Returns the base32 secret. persist, when
    given, is called with the secret before the platform is asked to switch the factor on, so that a secret the
    platform will ask for is never lost."""
    client = crm_api.EspoClient(base_url, username, password, transport)
    user_id = client.call("GET", "App/user")["user"]["id"]
    setup = client.call("POST", "UserSecurity/action/getTwoFactorUserSetupData", data={
        "id": user_id, "password": password, "auth2FAMethod": "Totp"})
    secret = setup["auth2FATotpSecret"]
    if persist:
        persist(secret)
    client.call("PUT", f"UserSecurity/{user_id}", data={
        "password": password, "auth2FA": True, "auth2FAMethod": "Totp", "code": totp.code(secret)})
    return secret


def change_password(base_url, username, current, new, totp_secret=None, transport=None):
    client = crm_api.EspoClient(base_url, username, current, transport, totp_secret=totp_secret)
    client.call("PUT", "UserSecurity/password", data={"password": new, "currentPassword": current})


def onboard(base_url, username, temporary, new=None, transport=None):
    """Set up an account that holds a temporary password: enrol the authenticator, then choose a new password.
    Returns (new password, authenticator secret)."""
    new = new or strong_password()
    secret = enrol(base_url, username, temporary, transport)
    change_password(base_url, username, temporary, new, totp_secret=secret, transport=transport)
    return new, secret


def write_tooling_secret_file(path, password, totp_secret):
    """Rewrite the private secret file of a tooling account with its password and authenticator secret, in place
    and atomically (a new private file beside it, then a rename), never readable by anyone else."""
    problem = crm_api.secret_file_problem(path)
    if problem:
        raise SetupError(problem)
    directory = os.path.dirname(path)
    fd, temporary = tempfile.mkstemp(prefix=".tooling-secret-", dir=directory)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"CRM_TOOL_SECRET={password}\n{crm_api.TOTP_LINE_NAME}={totp_secret}\n")
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def enrol_tooling_account(environ=None, transport=None):
    """Enrol the authenticator of the administrator tooling account the environment names, and keep its secret in
    that account's private file beside the password. Prints nothing secret."""
    environ = os.environ if environ is None else environ
    username, password = crm_api.credentials_from_env(environ)
    if crm_api.is_api_account(username):
        raise SetupError("an API tooling account has no second factor; only the administrator account does")
    if getattr(password, "totp_secret", None):
        raise SetupError("the secret file already holds an authenticator secret; nothing was changed")
    path = environ[crm_api.ENV_SECRET_FILE]
    enrol(environ.get(crm_api.ENV_BASE_URL, ""), username, str(password), transport,
          persist=lambda secret: write_tooling_secret_file(path, str(password), secret))
    return username


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv != ["enrol-tooling"]:
        print("usage: account_setup.py enrol-tooling   (CRM_BASE_URL, CRM_TOOL_USERNAME, CRM_TOOL_SECRET_FILE)",
              file=sys.stderr)
        return 2
    try:
        name = enrol_tooling_account()
    except (SetupError, crm_api.ConfigError, crm_api.ApiError) as err:
        print(f"account_setup.py: {err}", file=sys.stderr)
        return 1
    print(f"account {name}: authenticator enrolled; its secret is in the private secret file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
