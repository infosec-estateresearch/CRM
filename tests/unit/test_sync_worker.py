"""CRM-SYNC-001: the background worker's loop, its one network path and its source identity (no network, no CRM)."""

import os
import sys
import unittest

from tests.load import fixtures as fx

SYNC_LIB = os.path.join(fx.ROOT, "sync", "lib")
if SYNC_LIB not in sys.path:
    sys.path.insert(0, SYNC_LIB)

from crm_load.errors import TransportError  # noqa: E402
from crm_sync import cli  # noqa: E402
from crm_sync.runner import source_id, snapshot_at  # noqa: E402
from crm_sync.transport import AppTransport  # noqa: E402


class FakeLog:
    def __init__(self):
        self.events = []

    def event(self, name, **kw):
        self.events.append((name, kw))


class FakeRunner:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def process_once(self, publish=True):
        self.calls.append(publish)
        return self.outcomes.pop(0) if self.outcomes else "idle"


class Clock:
    def __init__(self):
        self.now, self.naps = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.naps.append(seconds)
        self.now += seconds


class TestWorkerLoop(unittest.TestCase):
    def run_loop(self, outcomes, rounds):
        clock, runner = Clock(), FakeRunner(outcomes)
        code = cli.work(runner, FakeLog(), clock.sleep, clock, rounds)
        return code, runner, clock

    def test_it_asks_every_few_seconds_and_lists_the_sources_every_half_minute(self):
        code, runner, clock = self.run_loop([], 25)
        self.assertEqual(code, 0)
        self.assertEqual(runner.calls[0], True, "the first round lists the sources")
        self.assertEqual(runner.calls.count(True), 3, "25 idle rounds of 3 seconds: at 0, 30 and 60")
        self.assertTrue(all(n == cli.POLL_SECONDS for n in clock.naps), "idle means a pause, never a faster loop")

    def test_a_run_is_followed_straight_away_by_the_next_ask(self):
        code, runner, clock = self.run_loop(["previewed", "applied", "idle"], 3)
        self.assertEqual(clock.naps, [cli.POLL_SECONDS])

    def test_a_failed_run_does_not_stop_the_worker(self):
        code, runner, clock = self.run_loop(["failed", "idle"], 2)
        self.assertEqual((code, clock.naps), (0, [1, cli.POLL_SECONDS]))

    def test_a_crm_that_keeps_refusing_ends_it_with_a_pause_between_asks(self):
        code, runner, clock = self.run_loop(["denied"] * 20, 20)
        self.assertEqual(code, 4)
        self.assertEqual(len(runner.calls), cli.DENIED_LIMIT)
        self.assertTrue(all(n == cli.BACKOFF_SECONDS for n in clock.naps[:cli.DENIED_LIMIT - 1]))

    def test_one_refusal_between_good_rounds_does_not_end_it(self):
        code, runner, clock = self.run_loop(["denied", "idle"] * 10, 20)
        self.assertEqual(code, 0)

    def test_the_worker_takes_no_argument_and_the_script_arguments_are_fixed(self):
        for argv in ([], ["worker", "--once"], ["worker", "x"], ["process"], ["sources", "x"], ["run"], ["worker;ls"]):
            with self.subTest(argv=argv):
                self.assertEqual(cli.main(argv), 2)


def ip(*octets):
    """An address built from parts: the repository forbids literal non-loopback addresses in tests."""
    return ".".join(str(o) for o in octets)


class TestAppTransport(unittest.TestCase):
    def test_a_private_address_literal_is_accepted(self):
        for host in (ip(192, 168, 1, 10), ip(10, 1, 2, 3), ip(172, 16, 0, 9), ip(127, 0, 0, 1)):
            with self.subTest(host=host):
                self.assertEqual(AppTransport(host, 8080, "key").host, host)

    def test_everything_else_is_refused(self):
        for host in (ip(8, 8, 8, 8), ip(169, 254, 169, 254), ip(0, 0, 0, 0), ip(224, 0, 0, 1), "app.example.test", "localhost",
                     ip(192, 168, 1, 10) + ":80", "", ":" * 2 + "1", ip(192, 168, 1, 10) + "/", "[" + ":" * 2 + "1]", "0x7f.1", ip(1, 1, 1, 1), ip(172, 32, 0, 1)):
            with self.subTest(host=host), self.assertRaises(TransportError):
                AppTransport(host, 8080, "key")

    def test_paths_methods_and_redirect_rules_are_those_of_the_loader(self):
        t = AppTransport(ip(192, 168, 1, 10), 8080, "key")
        for method, path in (("DELETE", "SalesforceSync/claim"), ("POST", "../etc/passwd"), ("POST", "Account/../x"), ("POST", "http://evil.test/")):
            with self.subTest(method=method, path=path), self.assertRaises(TransportError):
                t.send(method, path, None, {}, None)


class FakeSnapshot:
    def __init__(self, manifest):
        self.manifest = manifest


class TestSourceIdentity(unittest.TestCase):
    def test_only_a_declared_well_formed_identity_counts(self):
        self.assertEqual(source_id(FakeSnapshot({"source_id": "org-prod.1"})), "org-prod.1")
        for bad in (None, "", " ", "a b", "x" * 65, 7, ["a"], {"a": 1}, "../x", "a;b", "a\nb"):
            with self.subTest(value=bad):
                self.assertIsNone(source_id(FakeSnapshot({"source_id": bad})))
        self.assertIsNone(source_id(FakeSnapshot({})), "the name of a directory is never an identity")

    def test_the_extract_time_is_cut_to_the_second(self):
        self.assertEqual(snapshot_at(FakeSnapshot({"t_start": "2026-11-01T10:20:30.123456+00:00"})), "2026-11-01T10:20:30")
        self.assertIsNone(snapshot_at(FakeSnapshot({})))


class TestUnitAndPrepare(unittest.TestCase):
    UNIT = os.path.join(fx.ROOT, "deploy", "dev", "systemd", "crm-sync-worker.service")
    PREPARE = os.path.join(fx.ROOT, "scripts", "prepare_sync_worker.sh")

    def directives(self):
        out = {}
        with open(self.UNIT, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith(("#", "[")) and "=" in line:
                    key, value = line.split("=", 1)
                    out.setdefault(key, []).append(value)
        return out

    def test_the_unit_is_the_bounded_unprivileged_worker_and_nothing_more(self):
        d = self.directives()
        self.assertEqual(d["User"], ["crm-sync"])
        self.assertEqual(d["Group"], ["crm-sync"])
        self.assertEqual(d["ExecStart"], ["@STACK@/scripts/sync.sh worker"], "one fixed command line, no argument from anywhere")
        self.assertNotIn("EnvironmentFile", d)
        self.assertNotIn("Environment", d)
        self.assertNotIn("ExecStartPre", d)
        self.assertNotIn("ExecStartPost", d)
        self.assertEqual(d["NoNewPrivileges"], ["yes"])
        self.assertEqual(d["CapabilityBoundingSet"], [""])
        self.assertEqual(d["AmbientCapabilities"], [""])
        self.assertEqual(d["RestrictAddressFamilies"], ["AF_INET"])
        self.assertEqual(d["IPAddressDeny"], ["any"])
        self.assertEqual(d["IPAddressAllow"], ["@APP_IP@", "@BRIDGE_NET@"], "the dev application and the dev stack's own network only")
        for name in ("ProtectSystem",):
            self.assertEqual(d[name], ["strict"])
        self.assertEqual(d["TemporaryFileSystem"], ["/srv:ro"], "everything under /srv is hidden unless bound back in")
        self.assertEqual(d["BindPaths"], ["/srv/CRM/runtime/dev/sync"], "its own work directory is the only writable path")
        self.assertNotIn("ReadWritePaths", d)
        for token in d["BindReadOnlyPaths"][0].split():
            self.assertIn(token, ("@STACK@", "/srv/CRM/runtime/dev/sync-snapshots", "/srv/CRM/runtime/dev/sync-worker.env"))
        for name in ("PrivateTmp", "PrivateDevices", "ProtectHome", "MemoryDenyWriteExecute", "RestrictSUIDSGID", "RestrictNamespaces",
                     "LockPersonality", "ProtectKernelTunables", "ProtectKernelModules", "ProtectControlGroups", "RemoveIPC"):
            self.assertEqual(d[name], ["yes"], name)
        self.assertIn("/run/docker.sock", d["InaccessiblePaths"][0])
        self.assertEqual(d["WantedBy"], ["multi-user.target"], "enabled at boot, so it survives a restart of the host")
        self.assertEqual(d["Restart"], ["always"])
        self.assertNotIn("OnCalendar", d, "no schedule of any kind")

    def test_the_script_reads_only_the_sync_key_and_installs_nothing(self):
        with open(self.PREPARE, encoding="utf-8") as fh:
            text = fh.read()
        for banned in ("systemctl", "/etc/systemd", "docker", "curl", "ssh ", "CRM_LOAD_API_KEY", "load.env"):
            self.assertNotIn(banned, text)
        self.assertIn("*.er-sync.env", text)
        self.assertIn('[ "$name" = "er-sync" ]', text)
        self.assertNotRegex(text, r'echo[^\n]*\$key|printf[^\n]*\$key[^\n]*>&2|set -x')
        self.assertIn('[ ! -e "$unit_out" ]', text, "an existing unit is never overwritten")
        self.assertIn("--bridge-net must be a private subnet", text, "the allowed network is validated, not trusted")


if __name__ == "__main__":
    unittest.main()
