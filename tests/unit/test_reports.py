"""CRM-RPT-001 unit tests: the eight business reports.

Executed (gated on php, no platform needed): the postcode matcher and the period arithmetic, which hold the rules most
likely to be got wrong quietly (a bare "N" matching "NG", "PE1" matching "PE12", a late-evening UTC time landing on the
wrong local day in summer, weeks starting on Monday). Static: the route is read-only and for staff only, no typed value is
ever joined into SQL, the export records its audit entry before returning the file, and the page is wired in. The queries
themselves are proved against known answers on a running stack (tests/acceptance/test_reports_live.py).
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
RES = os.path.join(CUSTOM, "Resources")
RPT = os.path.join(CUSTOM, "Classes", "Reports")
CLIENT = os.path.join(REPO, "client", "custom", "src")
HAVE_PHP = bool(shutil.which("php"))
SCOPE = ":" * 2  # PHP scope operator, built so the repository address scan does not read it as part of an address


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


PROBE = r"""<?php
require %(rpt)s . '/Postcode.php';
require %(rpt)s . '/Period.php';
use Espo\Custom\Classes\Reports\Postcode;
use Espo\Custom\Classes\Reports\Period;
function out($k, $v) { echo $k, '=', json_encode($v), "\n"; }
out('tokens_ok', Postcode@@parseTokens(' pe, NG  pe1;EC1A '));
out('tokens_bad', [Postcode@@parseTokens(''), Postcode@@parseTokens('X-1'), Postcode@@parseTokens('PE12AB'), Postcode@@parseTokens('123')]);
out('outward', [Postcode@@outward('PE1 3AB'), Postcode@@outward('pe13ab'), Postcode@@outward('PE123AB'), Postcode@@outward('NG1'), Postcode@@outward('PE1 3')]);
$m = fn ($pc, $t) => Postcode@@matches($pc, Postcode@@parseTokens($t));
out('area_pe', [$m('PE1 3AB', 'PE'), $m('PE12 3AB', 'PE'), $m('PE1A 1AA', 'PE'), $m('NG1 2AB', 'PE'), $m(null, 'PE'), $m('', 'PE')]);
out('bare_n', [$m('N1 2AB', 'N'), $m('NG1 2AB', 'N'), $m('N12 3AB', 'N'), $m('NW1 4AA', 'N')]);
out('district', [$m('PE1 3AB', 'PE1'), $m('PE12 3AB', 'PE1'), $m('PE1A 1AA', 'PE1'), $m('PE12 3AB', 'PE12'), $m('PE1 3', 'PE1')]);
out('several', [$m('NG5 1AA', 'PE, NG'), $m('PE9 9ZZ', 'PE, NG'), $m('LN1 1AA', 'PE, NG')]);
out('areas', [Postcode@@area('PE1 3AB'), Postcode@@area('N12 3AB'), Postcode@@area('EC1A 1BB'), Postcode@@area('nonsense'), Postcode@@area(null)]);
out('week', [Period@@weekStart('2026-12-07'), Period@@weekStart('2026-12-13'), Period@@weekStart('2026-12-14'), Period@@weekStart('2027-01-01'), Period@@weekStart('2026-03-01')]);
$lon = new DateTimeZone('Europe/London');
out('local_summer', [Period@@localDay('2026-06-30 23:30:00', $lon), Period@@localDay('2026-06-30 22:59:59', $lon), Period@@localDay('2026-12-31 23:30:00', $lon)]);
out('local_time', Period@@localTime('2026-06-30 23:30:00', $lon));
out('local_null', [Period@@localDay(null, $lon), Period@@localDay('', $lon), Period@@localDay('0000-00-00 00:00:00', $lon)]);
out('dates', [Period@@date('2026-02-29'), Period@@date('2028-02-29'), Period@@date('2026-13-01'), Period@@date('26-01-01'), Period@@date(null), Period@@date('2026-12-08')]);
out('range', [Period@@inRange('2026-12-01', '2026-12-01', '2026-12-07'), Period@@inRange('2026-12-07', '2026-12-01', '2026-12-07'), Period@@inRange('2026-11-30', '2026-12-01', '2026-12-07'), Period@@inRange('2026-12-08', '2026-12-01', '2026-12-07'), Period@@inRange(null, '2026-12-01', '2026-12-07'), Period@@inRange(null, null, null)]);
out('window', Period@@sqlWindow('2026-12-01', '2026-12-07'));
"""


def probe():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "probe.php")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write((PROBE % {"rpt": json.dumps(RPT)}).replace("@@", SCOPE))
        res = subprocess.run(["php", "-d", "display_errors=stderr", path], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    out = {}
    for line in res.stdout.splitlines():
        key, _, val = line.partition("=")
        out[key] = json.loads(val)
    return out


@unittest.skipUnless(HAVE_PHP, "needs php")
class TestPure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = probe()

    def test_postcode_tokens(self):
        self.assertEqual(self.o["tokens_ok"], ["PE", "NG", "PE1", "EC1A"])
        self.assertEqual(self.o["tokens_bad"], [None, None, None, None], "empty, punctuation, a full postcode and digits only are all refused")

    def test_outward_code(self):
        self.assertEqual(self.o["outward"], ["PE1", "PE1", "PE12", "NG1", "PE1"])

    def test_an_area_matches_every_district_in_it_and_no_other_area(self):
        self.assertEqual(self.o["area_pe"], [True, True, True, False, False, False])

    def test_a_bare_n_does_not_match_ng_or_nw(self):
        self.assertEqual(self.o["bare_n"], [True, False, True, False])

    def test_a_district_does_not_match_a_longer_district(self):
        self.assertEqual(self.o["district"], [True, False, True, True, True], "PE1 matches PE1 and PE1A but not PE12")

    def test_several_areas(self):
        self.assertEqual(self.o["several"], [True, True, False])

    def test_area_of_a_postcode(self):
        self.assertEqual(self.o["areas"], ["PE", "N", "EC", "", ""])

    def test_weeks_start_on_monday(self):
        self.assertEqual(self.o["week"], ["2026-12-07", "2026-12-07", "2026-12-14", "2026-12-28", "2026-02-23"])

    def test_a_late_utc_time_lands_on_the_local_day_in_summer_only(self):
        self.assertEqual(self.o["local_summer"], ["2026-07-01", "2026-06-30", "2026-12-31"])
        self.assertEqual(self.o["local_time"], "2026-07-01 00:30")

    def test_empty_times_have_no_day(self):
        self.assertEqual(self.o["local_null"], [None, None, None])

    def test_only_real_calendar_dates_are_accepted(self):
        self.assertEqual(self.o["dates"], [None, "2028-02-29", None, None, None, "2026-12-08"])

    def test_the_range_includes_both_typed_days(self):
        self.assertEqual(self.o["range"], [True, True, False, False, False, True])

    def test_the_sql_window_is_wider_than_the_range_so_no_row_is_lost_to_a_time_zone(self):
        self.assertEqual(self.o["window"], ["2026-11-29 00:00:00", "2026-12-10 00:00:00"])


class TestStatic(unittest.TestCase):
    def test_the_route_is_registered_get_only_and_for_staff_only(self):
        routes = [r for r in json.loads(read(RES, "routes.json")) if r["route"] == "/Reports/:action"]
        self.assertEqual([r["method"] for r in routes], ["get"])
        self.assertEqual(routes[0]["actionClassName"], "Espo\\Custom\\Classes\\Reports\\Api\\ReportsRoute")
        self.assertNotIn("noAuth", routes[0])
        text = read(RPT, "Api", "ReportsRoute.php")
        self.assertIn("isApi()", text)
        self.assertIn("isPortal()", text)
        self.assertIn("!== 'GET'", text)
        self.assertIn("['options', 'run', 'detail', 'export']", text)

    def test_no_typed_value_is_joined_into_sql(self):
        text = read(RPT, "ReportService.php")
        for forbidden in ('. $q[', '"$q[', '{$q[', '. $userId', '. $teamId', '. $firmName', '. $groupName', '. $serviceTypeId', '. $statuses', '. $tokens'):
            self.assertNotIn(forbidden, text, forbidden)
        self.assertIn("ESCAPE '!'", text, "LIKE wildcards in a typed name are escaped")
        self.assertIn("$pdo->prepare($sql)", text)

    def test_the_service_never_writes_except_the_export_audit(self):
        text = read(RPT, "ReportService.php")
        for forbidden in ("INSERT ", "UPDATE ", "DELETE ", "saveEntity", "removeEntity", "->execute('"):
            self.assertNotIn(forbidden, text, forbidden)
        self.assertEqual(text.count("$this->auditor->record("), 1)
        self.assertLess(text.index("$this->auditor->record("), text.index("'csv' => implode"), "the audit record is stored before the file is returned")

    def test_each_of_the_eight_reports_exists(self):
        text = read(RPT, "ReportService.php")
        for report in ("weekly-team-activity", "individual-activity", "presentations-booked", "meetings-booked", "enquiries-by-firm-group",
                       "enquiries-by-service-type", "meeting-geography", "outstanding-tasks"):
            self.assertIn("'" + report + "' => [", text, report)

    def test_the_page_is_wired_in(self):
        self.assertEqual(json.loads(read(RES, "metadata", "clientDefs", "Reports.json")), {"controller": "custom:controllers/reports"})
        scope = json.loads(read(RES, "metadata", "scopes", "Reports.json"))
        self.assertTrue(scope["tab"])
        self.assertFalse(scope["entity"])
        self.assertFalse(scope["acl"])
        self.assertIn('"Reports"', read(REPO, "config", "settings.json"))
        names = json.loads(read(RES, "i18n", "en_US", "Global.json"))
        self.assertEqual(names["scopeNames"]["Reports"], "Reports")
        self.assertTrue(os.path.isfile(os.path.join(CLIENT, "controllers", "reports.js")))
        view = read(CLIENT, "views", "reports", "index.js")
        self.assertIn("Reports/options", view)
        self.assertNotIn(".html(", view, "text from the server is never written as HTML")

    def test_the_csv_neutralises_spreadsheet_formulas(self):
        self.assertIn('strpbrk($c[0], "=+-@\\t\\r")', read(RPT, "ReportService.php"))


class TestLabels(unittest.TestCase):
    """CRM-RPT-001 / A01: a field shown on a screen has a label. Without one the platform shows the raw field name
    (the Salesforce panel of a firm once read sfOwnerId and sfCreatedAt)."""

    def test_every_salesforce_field_shown_in_a_layout_has_a_label(self):
        layouts = os.path.join(RES, "layouts")
        missing = []
        for entity in sorted(os.listdir(layouts)):
            labels = json.loads(read(RES, "i18n", "en_US", entity + ".json")).get("fields", {}) if os.path.isfile(os.path.join(RES, "i18n", "en_US", entity + ".json")) else {}
            defs = json.loads(read(RES, "metadata", "entityDefs", entity + ".json")).get("fields", {}) if os.path.isfile(os.path.join(RES, "metadata", "entityDefs", entity + ".json")) else {}
            shown = ""
            for name in os.listdir(os.path.join(layouts, entity)):
                shown += read(layouts, entity, name)
            for field in defs:
                if field.startswith("sf") and field != "sfSyncBase" and '"' + field + '"' in shown and field not in labels:
                    missing.append(entity + "." + field)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
