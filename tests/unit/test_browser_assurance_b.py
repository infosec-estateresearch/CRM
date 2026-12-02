"""CRM-ACC-001B item 17 (browser assurance carry-over, narrow corrections only) and criterion A20.

a. the `.login-` alternative of the selector is gone from scripts/ and tests/;
b. every failure output is redacted of every secret of the run (general failure text, runner output and start logs);
c. a start that fails because `compose up` returns non-zero prints both log ends with the secrets replaced;
d. the Docker policy refuses a short `compose` command with its own refusal and admits `compose exec` only with the
   flag the command itself issues.
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_browser_assurance as base  # noqa: E402  (puts scripts/ on the path)
import browser_assurance as ba  # noqa: E402

REPO = base.REPO
P = base.P

# Known values for the run's secrets, so that a leak can be searched for.
DB, ROOT, ADMIN = "db-secret-aaaa1111", "root-secret-bbbb2222", "admin-secret-cccc3333"
NONCE = ("c0ffee" * 20)[:32]
SECRET_TEXTS = (DB, ROOT, ADMIN, NONCE)


def token_hex(n=32):
    return ("c0ffee" * 20)[: 2 * n]


def token_urlsafe(_n=32, _it=iter((DB, ROOT, ADMIN))):
    return next(_it)


class ItemSeventeenA(unittest.TestCase):
    def test_the_alternative_login_selector_occurs_nowhere_in_scripts_or_tests(self):
        needle = ".login-" + "container"  # built, so that this file does not hold it
        found = []
        for top in ("scripts", "tests"):
            for dirpath, dirs, files in os.walk(os.path.join(REPO, top)):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for name in files:
                    path = os.path.join(dirpath, name)
                    try:
                        with open(path, encoding="utf-8") as fh:
                            if needle in fh.read():
                                found.append(os.path.relpath(path, REPO))
                    except (UnicodeDecodeError, OSError):
                        continue
        self.assertEqual(found, [])

    def test_the_session_check_looks_for_the_login_form_alone(self):
        with open(os.path.join(REPO, "scripts", "browser_assurance_journeys.py"), encoding="utf-8") as fh:
            src = fh.read()
        body = src.split("def session_usable")[1].split("\ndef ")[0]
        self.assertIn('c.page.locator("#login").count()', body)


class ItemSeventeenD(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.run_dir = os.path.join(self.tmp, "run")
        self.out = os.path.join(self.tmp, "out")
        os.makedirs(self.run_dir)
        os.makedirs(self.out)
        self.policy = ba.Policy(P, REPO, self.run_dir, self.out, ba.pinned_images(REPO))
        self.compose = ["compose", "-p", P, "-f", os.path.join(self.run_dir, "compose.json")]

    def test_a_short_compose_command_is_refused_by_the_policy_itself(self):
        full = self.compose + ["up", "-d"]
        for n in range(1, len(self.compose) + 1):  # compose, -p, project, -f, file: no subcommand
            with self.assertRaises(ba.RunError) as ctx:
                self.policy.check(full[:n])
            self.assertIn("incomplete", str(ctx.exception), full[:n])
        self.policy.check(self.compose + ["stop"])  # a subcommand with nothing after it is still admitted

    def test_compose_exec_admits_only_the_flag_the_command_issues(self):
        for args in (["-T", "crm-app", "sh", "-ec", "true"],
                     ["-T", "crm-app", "su", "-s", "/bin/sh", "www-data", "-c", "cd /var/www/html && true"],
                     ["-T", "crm-app", "true"]):
            self.policy.check(self.compose + ["exec"] + args)
        for args in (["-T", "-u", "root", "crm-app", "true"], ["-T", "--user", "root", "crm-app", "true"],
                     ["-T", "-e", "X=1", "crm-app", "true"], ["-T", "--env", "X=1", "crm-app", "true"],
                     ["-T", "--privileged", "crm-app", "true"], ["-T", "-w", "/", "crm-app", "true"],
                     ["-T", "--workdir", "/", "crm-app", "true"], ["-T", "--index", "2", "crm-app", "true"],
                     ["-T", "-d", "crm-app", "true"], ["-d", "-T", "crm-app", "true"],
                     ["crm-app", "true"], ["-T", "crm-db", "true"], ["-T", "crm-app"], ["-T", "crm-app", "-x"],
                     ["-T"], []):
            with self.assertRaises(ba.RunError, msg=args):
                self.policy.check(self.compose + ["exec"] + args)


class SecretFakeDocker(base.FakeDocker):
    """A fake docker whose failure output carries the run's secrets, so that a leak shows."""

    def __init__(self, fail_at, **kw):
        super().__init__(**kw)
        self.fail_at = fail_at

    def __call__(self, argv, **kw):
        args = argv[1:] if argv[0] == "docker" else argv
        text = f"detail {DB} {ROOT} {ADMIN} {NONCE} end"
        if args[0] == "compose" and len(args) > 5:
            sub = args[5]
            if sub == "up" and self.fail_at == "up":
                self.calls.append(args)
                return subprocess.CompletedProcess(argv, 1, text, "")
            if sub == "logs":
                self.calls.append(args)
                return subprocess.CompletedProcess(argv, 0, f"log of {args[-1]}: {text}", "")
            if sub == "exec" and self.fail_at == "exec":
                self.calls.append(args)
                return subprocess.CompletedProcess(argv, 1, text, "")
            if sub == "exec" and self.fail_at == "unexpected":
                self.calls.append(args)
                raise RuntimeError(text)
        if args[0] == "run" and "--name" in args and args[args.index("--name") + 1].endswith("-runner") \
                and self.fail_at == "runner":
            super().__call__(argv, **kw)
            return subprocess.CompletedProcess(argv, 1, f"[runner] FAILED: {text}", "")
        return super().__call__(argv, **kw)


class ItemSeventeenBC(unittest.TestCase):
    def go(self, fake):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        err = io.StringIO()
        with mock.patch.object(ba.subprocess, "run", fake), mock.patch.dict(os.environ, {"TMPDIR": tmp}), \
                mock.patch.object(ba.tempfile, "tempdir", tmp), \
                mock.patch.object(ba.secrets, "token_urlsafe", side_effect=iter((DB, ROOT, ADMIN))), \
                mock.patch.object(ba.secrets, "token_hex", side_effect=token_hex), \
                contextlib.redirect_stderr(err):
            rc = ba.main(["run", "--out", os.path.join(tmp, "out"), "--journey", "J1"])
        return rc, err.getvalue()

    def assert_no_secret(self, text):
        for value in SECRET_TEXTS:
            self.assertNotIn(value, text)

    def check_both_logs_printed_redacted(self, err):
        self.assertIn("end of crm-app log:\nlog of crm-app: detail [secret] [secret] [secret] [secret] end", err)
        self.assertIn("end of crm-db log:\nlog of crm-db: detail [secret] [secret] [secret] [secret] end", err)
        self.assertIn("FAILED: RunError: stack did not start: detail [secret]", err)
        self.assert_no_secret(err)

    def test_c_a_start_that_fails_because_compose_up_returns_non_zero_prints_both_log_ends_redacted(self):
        rc, err = self.go(SecretFakeDocker("up"))
        self.assertEqual(rc, 1)
        self.check_both_logs_printed_redacted(err)

    def test_c_the_check_fails_when_the_log_printing_is_removed_from_that_failure_path(self):
        with mock.patch.object(ba, "_start_logs", lambda *a, **k: None):
            rc, err = self.go(SecretFakeDocker("up"))
        self.assertEqual(rc, 1)
        with self.assertRaises(AssertionError):
            self.check_both_logs_printed_redacted(err)

    def test_c_the_check_fails_when_the_logs_are_printed_unredacted(self):
        def unredacted(docker, compose, sec):
            for svc in ("crm-app", "crm-db"):
                proc = docker(*compose, "logs", "--no-color", "--tail", "60", svc, check=False)
                print(f"[browser-assurance] end of {svc} log:\n" + (proc.stdout or ""), file=sys.stderr, flush=True)
        with mock.patch.object(ba, "_start_logs", unredacted):
            rc, err = self.go(SecretFakeDocker("up"))
        with self.assertRaises(AssertionError):
            self.check_both_logs_printed_redacted(err)

    def test_b_a_docker_command_error_is_redacted_of_every_secret(self):
        rc, err = self.go(SecretFakeDocker("exec"))
        self.assertEqual(rc, 1)
        self.assertIn("FAILED: RunError: docker compose failed (1): detail [secret] [secret] [secret] [secret] end", err)
        self.assert_no_secret(err)

    def test_b_the_runner_output_and_its_failure_are_redacted(self):
        rc, err = self.go(SecretFakeDocker("runner"))
        self.assertEqual(rc, 1)
        self.assertIn("[runner] FAILED: detail [secret] [secret] [secret] [secret] end", err)
        self.assert_no_secret(err)

    def test_b_an_unexpected_error_is_redacted_by_the_commands_own_failure_handler(self):
        rc, err = self.go(SecretFakeDocker("unexpected"))
        self.assertEqual(rc, 1)
        self.assertIn("FAILED: RuntimeError: detail [secret] [secret] [secret] [secret] end", err)
        self.assert_no_secret(err)

    def test_b_a_secret_cut_by_the_length_limit_is_still_replaced(self):
        # the text is redacted before it is cut to its last 1500 characters, never after
        padding = "x" * 1490
        docker = ba.Docker(ba.Policy(P, REPO, tempfile.gettempdir(), tempfile.gettempdir(), ba.pinned_images(REPO)))
        docker.secret_values = [ADMIN]
        with mock.patch.object(ba.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 1, padding + ADMIN, "")):
            with self.assertRaises(ba.RunError) as ctx:
                docker("ps", "-a", "-q", "--filter", f"label={ba.LABEL}={P}")
        self.assertNotIn(ADMIN[:8], str(ctx.exception))

    def test_every_secret_of_the_run_is_in_the_one_list(self):
        self.assertEqual(sorted(ba.SECRET_KEYS), ["admin", "db", "db_root", "proof"])
        self.assertEqual(ba._secret_values({"db": "a", "db_root": "b", "admin": "c", "proof": "d", "admin_user": "u"}),
                         ["a", "b", "c", "d"])


if __name__ == "__main__":
    unittest.main()
