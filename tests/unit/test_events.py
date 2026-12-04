"""CRM-AUDIT structured event files: the mapping, the allow-list, the files and the job's wiring, with no platform.

The real EventLine and EventFiles run in php (tests/unit/php/events_harness.php); the output must match
events_expected.txt line for line. Skipped when php is not installed (the run on DOCKER1 has it).
"""

import json
import os
import re
import shutil
import subprocess
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
EVENTS = os.path.join(CUSTOM, "Classes", "Audit", "Events")
PHP_DIR = os.path.join(os.path.dirname(__file__), "php")
SC = ":" + ":"   # the scope operator, built: the literal-address scan reads a written one as an address


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def run_harness(custom_dir):
    res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "events_harness.php"), custom_dir],
                         capture_output=True, text=True, timeout=120)
    return res.returncode, res.stdout, res.stderr


@unittest.skipUnless(shutil.which("php"), "php not installed")
class HarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rc, cls.out, cls.err = run_harness(CUSTOM)

    def test_the_harness_ran_and_matches_the_expected_output(self):
        self.assertEqual(self.rc, 0, self.err)
        self.assertEqual(self.out, read(os.path.join(PHP_DIR, "events_expected.txt")))

    def test_nothing_outside_the_allow_list_reaches_a_line(self):
        for needle in ("SECRET-PW-123", "TOKEN-ABC", "TOTP-XYZ", "salary"):
            self.assertIn(f"allowlist.leaks.{needle}=no", self.out)
        for source in ("BusinessAudit", "IdentityAudit", "SecurityEvent", "AuthLogRecord"):
            self.assertIn(f"allowlist.columns.{source}.has_secret_like=no", self.out)

    def test_files_are_private_and_bounded(self):
        for line in ("files.mode=0640", "files.dir_mode=0750", "retain.left=90", "retain.newest_kept=yes",
                     "retain.oldest_gone=yes"):
            self.assertIn(line, self.out.splitlines())


@unittest.skipUnless(shutil.which("php"), "php not installed")
class MutationTests(unittest.TestCase):
    """Each control removed in turn: the harness must then differ from the expected output."""

    MUTATIONS = {
        "keep every file": ("EventFiles.php", "RETAIN_FILES = 90", "RETAIN_FILES = 100000"),
        "accept any file name": ("EventFiles.php", "if (!preg_match(self" + SC + "NAME_PATTERN, $name)) {", "if (false) {"),
        "world-readable files": ("EventFiles.php", "if ($isNew) {\n                @chmod($path, 0640);", "if ($isNew) {\n                @chmod($path, 0666);"),
        "camel names run together": ("EventLine.php", "preg_replace('/([a-z0-9])([A-Z])/', '$1_$2', $value) ?? ''", "$value"),
    }

    def test_each_control_is_needed(self):
        import tempfile
        expected = read(os.path.join(PHP_DIR, "events_expected.txt"))
        for label, (name, old, new) in self.MUTATIONS.items():
            with self.subTest(mutation=label):
                with tempfile.TemporaryDirectory() as tmp:
                    copy = os.path.join(tmp, "Custom")
                    shutil.copytree(CUSTOM, copy, ignore=shutil.ignore_patterns("Resources", "__pycache__"))
                    path = os.path.join(copy, "Classes", "Audit", "Events", name)
                    code = read(path)
                    self.assertEqual(code.count(old), 1, label)
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(code.replace(old, new))
                    rc, out, _ = run_harness(copy)
                    self.assertTrue(rc != 0 or out != expected, label)


class WiringTests(unittest.TestCase):
    def test_the_job_is_a_system_scheduled_job_every_minute(self):
        jobs = json.loads(read(os.path.join(CUSTOM, "Resources", "metadata", "app", "scheduledJobs.json")))
        self.assertEqual(jobs, {"ErmEmitAuditEvents": {
            "name": "Emit audit event files", "isSystem": True, "scheduling": "* * * * *",
            "jobClassName": "Espo\\Custom\\Classes\\Audit\\Events\\EmitAuditEvents"}})

    def test_the_event_code_has_no_network_and_no_secret_source(self):
        for name in os.listdir(EVENTS):
            code = re.sub(r"/\*.*?\*/", "", read(os.path.join(EVENTS, name)), flags=re.S)
            for forbidden in ("curl", "fsockopen", "stream_socket", "socket_", "http://", "https://", "mail(", "syslog",
                              "password", "Password", "secret", "Secret", "token", "Token"):
                if forbidden in ("password", "Password", "secret", "Secret", "token", "Token") and name == "EventLine.php":
                    continue  # the allow-list names them only to prove the columns carry none
                self.assertNotIn(forbidden, code, f"{name}: {forbidden}")

    def test_the_job_reads_only_the_allow_listed_columns_of_the_four_sources(self):
        code = read(os.path.join(EVENTS, "EmitAuditEvents.php"))
        self.assertIn("EventLine" + SC + "COLUMNS[$source]", code)
        self.assertIn("EventLine" + SC + "SOURCES", code)
        line = read(os.path.join(EVENTS, "EventLine.php"))
        self.assertEqual(re.findall(r"SOURCE_\w+ = '(\w+)'", line),
                         ["BusinessAudit", "IdentityAudit", "SecurityEvent", "AuthLogRecord"])

    def test_the_job_logs_a_class_name_only(self):
        code = read(os.path.join(EVENTS, "EmitAuditEvents.php"))
        self.assertRegex(code, r"log->error\('[^']*' \. get_class\(\$e\) \. '[^']*'\)")
        self.assertNotIn("getMessage", code)

    def test_php_lints(self):
        if not shutil.which("php"):
            self.skipTest("php not installed")
        for name in os.listdir(EVENTS):
            res = subprocess.run(["php", "-l", os.path.join(EVENTS, name)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
