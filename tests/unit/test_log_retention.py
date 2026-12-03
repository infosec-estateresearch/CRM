"""CRM-AUDIT: the retention and log-bounds check fails when each setting is deliberately broken."""

import copy
import json
import os
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import log_retention  # noqa: E402

GOOD = {
    "release": {"cleanupActionHistoryPeriod": "6 months", "cleanupAuthLogPeriod": "13 months",
                "cleanupAudit": False, "cleanupDeletedRecords": False},
    "logger": {"maxFileNumber": 90, "rotation": True, "printTrace": False, "sql": False, "sqlFailed": False,
               "databaseHandler": False, "level": "WARNING"},
    "containers": {s: {"driver": "json-file", "max-size": "10m", "max-file": "5"} for s in log_retention.SERVICES},
}


def broken(path, value):
    facts = copy.deepcopy(GOOD)
    node = facts
    for key in path[:-1]:
        node = node[key]
    if value is KeyError:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return facts


class TestRetention(unittest.TestCase):
    def test_the_good_facts_pass(self):
        self.assertEqual(log_retention.evaluate(GOOD), [])

    def test_each_setting_broken_fails_the_check(self):
        cases = [
            (("release", "cleanupActionHistoryPeriod"), "1 month"),
            (("release", "cleanupActionHistoryPeriod"), None),
            (("release", "cleanupAuthLogPeriod"), "3 months"),
            (("release", "cleanupAudit"), True),
            (("release", "cleanupDeletedRecords"), True),
            (("logger", "maxFileNumber"), 30),
            (("logger", "maxFileNumber"), KeyError),
            (("logger", "maxFileNumber"), "90"),
            (("logger", "rotation"), False),
            (("logger", "printTrace"), True),
            (("logger", "sql"), True),
            (("logger", "sqlFailed"), True),
            (("logger", "databaseHandler"), True),
            (("logger", "level"), "DEBUG"),
            (("logger", "level"), "INFO"),
            (("containers", "crm-app", "driver"), "local"),
            (("containers", "crm-db", "max-size"), KeyError),
            (("containers", "crm-daemon", "max-file"), KeyError),
            (("containers", "crm-daemon", "max-file"), "0"),
            (("containers", "crm-app", "max-size"), "10g"),
            (("containers", "crm-app", "max-size"), "ten"),
            (("containers", "crm-db"), None),
        ]
        for path, value in cases:
            with self.subTest(path=path, value=value):
                self.assertTrue(log_retention.evaluate(broken(path, value)), "the check passed a broken setting")

    def test_a_missing_service_fails_the_check(self):
        facts = copy.deepcopy(GOOD)
        del facts["containers"]["crm-daemon"]
        self.assertTrue(log_retention.evaluate(facts))

    def test_the_checked_in_compose_files_and_release_settings_pass(self):
        self.assertEqual(log_retention.main(["static", "dev"]), 0)

    def test_the_beta_compose_file_is_untouched_by_this_work_and_the_gap_is_reported(self):
        # deploy/beta/compose.json is not changed by CRM-AUDIT (beta stays untouched until its own release); the
        # check reports that its services have no log bound, so the release decision sees it (docs/LOGGING.md).
        self.assertEqual(log_retention.main(["static", "beta"]), 1)

    def test_every_compose_service_has_a_log_bound(self):
        for rel in ("deploy/compose.json",):
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                services = json.load(fh)["services"]
            for name, body in services.items():
                with self.subTest(file=rel, service=name):
                    log = body.get("logging") or {}
                    self.assertEqual(log.get("driver"), "json-file")
                    self.assertTrue(log.get("options", {}).get("max-size"))
                    self.assertTrue(log.get("options", {}).get("max-file"))


if __name__ == "__main__":
    unittest.main()
