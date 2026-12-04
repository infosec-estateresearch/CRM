"""CRM-SYNC-001: the preview's three-way comparison, on synthetic sealed snapshots and an in-memory CRM.

No network, no Salesforce, no write. ``emulate`` applies a plan the way the server's guarded write does (fields set,
baseline stamped) so a second preview can be compared with the first.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

from tests.load import fixtures as fx

from crm_load.mapping import Mapper, load_json
from crm_load.names import NameParser
from crm_load.snapshot import open_snapshot

SYNC_LIB = os.path.join(fx.ROOT, "sync", "lib")
if SYNC_LIB not in sys.path:
    sys.path.insert(0, SYNC_LIB)

from crm_sync.canon import field_hash  # noqa: E402
from crm_sync.ownership import Ownership  # noqa: E402
from crm_sync.plan import build_plan, order_items  # noqa: E402

OWN = Ownership.load(fx.ROOT)
MAPPING = load_json("mapping.json")
MV = MAPPING["mappingVersion"]
SF = lambda prefix, n: fx.sid(prefix, n)  # noqa: E731
A = [SF("001", i) for i in range(1, 8)]
C = [SF("003", i) for i in range(1, 6)]


def acct(i, **kw):
    row = dict(Id=A[i], Name=f"Firm {i}", ParentId=None, Type="Tier 1", Industry="Solicitor", Phone=f"+44 1632 9700{i:02d}",
               Website=f"https://f{i}.example.test", OwnerId=None, Description=f"About {i}", ShippingStreet=f"{i} Street",
               ShippingCity="Town", TLP__c="TLP", IsDeleted=False, CreatedDate=fx.CREATED,
               SystemModstamp="2026-11-20T10:00:00.000+0000")
    row.update(kw)
    return row


def cont(i, account=0, **kw):
    row = dict(Id=C[i], AccountId=A[account] if account is not None else None, FirstName=f"First{i}", LastName=f"Last{i}",
               Salutation="Mr.", Title="Partner", Email=f"c{i}@example.test", Phone=None, MobilePhone=None,
               MailingStreet="1 Road", MailingCity="Town", OwnerId=None, IsDeleted=False, CreatedDate=fx.CREATED,
               SystemModstamp="2026-11-20T10:00:00.000+0000")
    row.update(kw)
    return row


def stamp(entity, sf, values, mapping=MV, source=None):
    return json.dumps({"v": 1, "mapping": mapping, "run": "r0", "s": source,
                       "f": {f: field_hash(sf, f, v, f in set(MAPPING.get("textAttributes", {}).get(entity, ()))) for f, v in values.items()}})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sync-unit.")
        self.addCleanup(lambda: (fx.unseal(self.tmp), shutil.rmtree(self.tmp, ignore_errors=True)))
        self.n = 0

    def snapshot(self, accounts, contacts):
        self.n += 1
        data = dict(fx.org(), Account=accounts, Contact=contacts)
        path = fx.write_snapshot(os.path.join(self.tmp, f"s{self.n}"), data)
        snap = open_snapshot(path)
        self.assertTrue(snap.synthetic)
        mapper = Mapper(MAPPING, load_json("lead_source_map.json"), NameParser(load_json("name_patterns.json")["patterns"]),
                        snap.as_of, snap.t_start, synthetic=True)
        return snap, mapper

    def plan(self, snap, mapper, crm=None, deleted=None, mode="full", mark=None, users=None, source=None):
        crm = crm or {"Account": {}, "Contact": {}}
        return build_plan(snap, mapper, MAPPING, OWN, crm, users or {}, deleted or {"Account": set(), "Contact": set()}, mode, mark,
                          source=source)

    def imported(self, entity, mapper, row, crm_id, **local):
        """A CRM record as a previous sync left it: the row's mapped values, stamped with their hashes."""
        from crm_sync.plan import _attrs
        from crm_load.engine import EspoContext
        attrs = _attrs(mapper, entity, row, EspoContext({"User": {}, "Account": {}, "Contact": {}, "ServiceType": {}}))
        fields = OWN.salesforce(entity)
        rec = {k: attrs.get(k) for k in set(fields) | set(OWN.create_only(entity)) if k in attrs}
        rec.update(id=crm_id, sfId=row["Id"], identityStatus="active", sfSyncBase=stamp(entity, row["Id"], {f: attrs[f] for f in fields if f in attrs}))
        if entity == "Contact":
            rec["accountId"] = "acct-x"
        rec.update(local)
        return rec

    @staticmethod
    def emulate(plan, crm, run="r1", source=None, items=None):
        """What the server's guarded write does with each item (create, update, rebase), for a second preview."""
        ids = 0
        for item in (items if items is not None else order_items(plan)):
            side = crm[item["entity"]]
            if item["op"] == "create":
                ids += 1
                rec = dict(item["set"], id=f"new-{item['sfId']}", sfId=item["sfId"], identityStatus="active")
                if item.get("link"):
                    rec[item["link"]["field"]] = item["link"].get("id") or f"new-{item['link']['sfId']}"
                rec["sfSyncBase"] = json.dumps({"v": 1, "mapping": item["mapping"], "run": run, "s": source, "f": item["base"]})
                side[item["sfId"]] = rec
            else:
                rec = side[item["sfId"]]
                rec.update(item["set"])
                old = json.loads(rec.get("sfSyncBase") or '{"f":{}}')
                old["f"].update(item["base"])
                old.update(mapping=item["mapping"], run=run, s=source)
                rec["sfSyncBase"] = json.dumps(old)


class TestCreates(Base):
    def test_everything_new_is_planned_parents_first(self):
        snap, mapper = self.snapshot([acct(2, ParentId=A[1]), acct(1, ParentId=A[0]), acct(0)], [cont(0, account=2), cont(1, account=None)])
        plan = self.plan(snap, mapper)
        order = [(i["entity"], i["sfId"]) for i in order_items(plan)]
        self.assertEqual(order, [("Account", A[0]), ("Account", A[1]), ("Account", A[2]), ("Contact", C[0]), ("Contact", C[1])])
        self.assertEqual(plan.result_counts()["create"], 5)
        self.assertEqual(plan.reasons, {})
        self.assertIsNone(plan.items[0].get("link") if plan.items[0]["sfId"] == A[0] else None)
        child = next(i for i in plan.items if i["sfId"] == A[1])
        self.assertEqual(child["link"], {"field": "parentId", "sfId": A[0], "id": None})

    def test_a_parent_already_in_the_crm_is_linked_by_its_id(self):
        snap, mapper = self.snapshot([acct(0), acct(1, ParentId=A[0])], [])
        crm = {"Account": {A[0]: self.imported("Account", mapper, acct(0), "crm-a0")}, "Contact": {}}
        plan = self.plan(snap, mapper, crm)
        self.assertEqual([i["sfId"] for i in plan.items], [A[1]])
        self.assertEqual(plan.items[0]["link"], {"field": "parentId", "sfId": A[0], "id": "crm-a0"})

    def test_unresolved_parent_and_loops_are_held_not_created_without_a_parent(self):
        snap, mapper = self.snapshot([acct(0, ParentId=A[6]), acct(1, ParentId=A[2]), acct(2, ParentId=A[1]), acct(3, ParentId=A[3]), acct(4)], [])
        plan = self.plan(snap, mapper)
        self.assertEqual([i["sfId"] for i in plan.items], [A[4]])
        self.assertEqual(plan.reasons, {"parent_unresolved": 4})

    def test_parent_soft_deleted_in_salesforce_is_held(self):
        snap, mapper = self.snapshot([acct(0, IsDeleted=True), acct(1, ParentId=A[0])], [])
        plan = self.plan(snap, mapper)
        self.assertEqual(plan.items, [])
        self.assertEqual(plan.reasons, {"parent_unresolved": 1})

    def test_contact_needs_its_account_and_never_one_that_is_retired(self):
        snap, mapper = self.snapshot([acct(0), acct(1)], [cont(0, account=0), cont(1, account=2), cont(2, account=1), cont(3, account=None)])
        crm = {"Account": {A[1]: dict(self.imported("Account", mapper, acct(1), "crm-a1"), identityStatus="retired")}, "Contact": {}}
        plan = self.plan(snap, mapper, crm)
        made = {i["sfId"] for i in plan.items if i["entity"] == "Contact"}
        self.assertEqual(made, {C[0], C[3]})
        self.assertEqual(plan.reasons, {"account_unresolved": 1, "account_inactive": 1})

    def test_a_firm_deleted_here_is_not_recreated(self):
        snap, mapper = self.snapshot([acct(0), acct(1)], [])
        plan = self.plan(snap, mapper, deleted={"Account": {A[0]}, "Contact": set()})
        self.assertEqual([i["sfId"] for i in plan.items], [A[1]])
        self.assertEqual(plan.reasons, {"deleted_here": 1})

    def test_duplicate_ids_hold_every_copy(self):
        snap, mapper = self.snapshot([acct(0), acct(0, Name="Other"), acct(1)], [])
        plan = self.plan(snap, mapper)
        self.assertEqual([i["sfId"] for i in plan.items], [A[1]])
        self.assertEqual(plan.reasons, {"duplicate_id": 2})

    def test_a_missing_required_value_or_an_overlong_one_is_held(self):
        snap, mapper = self.snapshot([acct(0, Name=""), acct(1, Name="x" * 300), acct(2)], [cont(0, LastName=None)])
        plan = self.plan(snap, mapper)
        self.assertEqual({i["sfId"] for i in plan.items}, {A[2]})
        self.assertEqual(plan.reasons, {"required": 2, "value_too_long": 1})


class TestThreeWay(Base):
    def setup_one(self, sf_change=None, local=None, baseline=True, mapping=MV):
        row = acct(0)
        snap0, mapper = self.snapshot([row], [])
        rec = self.imported("Account", mapper, row, "crm-a0", **(local or {}))
        if not baseline:
            rec["sfSyncBase"] = None
        elif mapping != MV:
            rec["sfSyncBase"] = stamp("Account", A[0], {"name": row["Name"]}, mapping)
        snap, mapper = self.snapshot([dict(row, **(sf_change or {}))], [])
        return snap, mapper, {"Account": {A[0]: rec}, "Contact": {}}

    def test_nothing_changed_is_nothing(self):
        plan = self.plan(*self.setup_one()[:2], self.setup_one()[2])
        self.assertEqual((plan.items, plan.counts.get("unchanged")), ([], 1))

    def test_a_salesforce_change_is_applied(self):
        snap, mapper, crm = self.setup_one(sf_change={"Name": "Renamed", "Website": "https://new.example.test"})
        plan = self.plan(snap, mapper, crm)
        item = plan.items[0]
        self.assertEqual((item["op"], item["set"], item["expect"]), ("update", {"name": "Renamed", "website": "https://new.example.test"},
                                                                   {"name": "Firm 0", "website": "https://f0.example.test"}))

    def test_a_local_edit_is_kept_and_nothing_is_written(self):
        snap, mapper, crm = self.setup_one(local={"name": "Edited here"})
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.items, plan.counts.get("local_edit_kept"), plan.counts.get("unchanged")), ([], 1, 1))

    def test_both_sides_changed_is_a_conflict_and_the_record_is_held(self):
        snap, mapper, crm = self.setup_one(sf_change={"Name": "Theirs", "Website": "https://t.example.test"}, local={"name": "Ours"})
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.items, plan.reasons), ([], {"conflict": 1}))

    def test_no_baseline_and_a_difference_is_held_not_guessed(self):
        snap, mapper, crm = self.setup_one(sf_change={"Name": "Theirs"}, baseline=False)
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.items, plan.reasons), ([], {"no_baseline": 1}))

    def test_no_baseline_and_no_difference_only_establishes_the_baseline(self):
        snap, mapper, crm = self.setup_one(baseline=False)
        plan = self.plan(snap, mapper, crm)
        self.assertEqual([(i["op"], i["set"]) for i in plan.items], [("rebase", {})])
        self.emulate(plan, crm)
        self.assertEqual(self.plan(snap, mapper, crm).items, [])

    def test_a_baseline_from_another_mapping_is_held(self):
        snap, mapper, crm = self.setup_one(mapping=MV - 1)
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.items, plan.reasons), ([], {"mapping_changed": 1}))

    def test_blank_in_salesforce_clears_when_the_crm_is_untouched_and_not_otherwise(self):
        snap, mapper, crm = self.setup_one(sf_change={"Website": None})
        self.assertEqual(self.plan(snap, mapper, crm).items[0]["set"], {"website": None})
        snap, mapper, crm = self.setup_one(sf_change={"Website": None}, local={"website": "https://mine.example.test"})
        self.assertEqual(self.plan(snap, mapper, crm).reasons, {"conflict": 1})

    def test_ermowned_and_createonly_fields_are_never_in_a_plan(self):
        snap, mapper, crm = self.setup_one(sf_change={"Name": "X", "Phone": "+44 1632 000000", "ParentId": A[1], "OwnerId": SF("005", 1)},
                                           local={"firmGroupId": "g1", "identityStatus": "retired", "successorId": "s1"})
        plan = self.plan(snap, mapper, crm)
        self.assertEqual(set(plan.items[0]["set"]), {"name"})
        self.assertEqual(plan.counts.get("createonly_differs"), 1)

    def test_second_run_after_applying_is_a_no_op(self):
        snap, mapper, crm = self.setup_one(sf_change={"Name": "Renamed"})
        first = self.plan(snap, mapper, crm)
        self.assertEqual(len(first.items), 1)
        self.emulate(first, crm)
        second = self.plan(snap, mapper, crm)
        self.assertEqual((second.items, second.counts.get("unchanged")), ([], 1))

    def test_creates_then_a_second_run_is_a_no_op(self):
        snap, mapper = self.snapshot([acct(0), acct(1, ParentId=A[0])], [cont(0, account=1)])
        crm = {"Account": {}, "Contact": {}}
        first = self.plan(snap, mapper, crm)
        self.assertEqual(first.result_counts()["create"], 3)
        self.emulate(first, crm)
        second = self.plan(snap, mapper, crm)
        self.assertEqual([i for i in second.items if i["op"] != "rebase"], [])

    def test_a_contact_title_without_a_firm_is_not_compared(self):
        snap0, mapper = self.snapshot([acct(0)], [cont(0, account=0)])
        rec = self.imported("Contact", mapper, cont(0, account=0), "crm-c0", accountId=None, title=None)
        snap, mapper = self.snapshot([acct(0)], [cont(0, account=0)])
        plan = self.plan(snap, mapper, {"Account": {A[0]: self.imported("Account", mapper, acct(0), "crm-a0")}, "Contact": {C[0]: rec}})
        self.assertNotIn("title", [f for i in plan.items for f in i["set"]])
        self.assertEqual(plan.reasons, {})


class TestConflictResolution(Base):
    def conflicted(self, source=None):
        row = acct(0)
        snap0, mapper = self.snapshot([row], [])
        rec = self.imported("Account", mapper, row, "crm-a0", name="Ours", website="https://ours.example.test")
        snap, mapper = self.snapshot([dict(row, Name="Theirs", Website="https://theirs.example.test")], [])
        return snap, mapper, {"Account": {A[0]: rec}, "Contact": {}}

    def test_a_conflict_is_still_held_and_offers_two_choices_that_never_touch_other_fields(self):
        snap, mapper, crm = self.conflicted()
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.items, plan.reasons), ([], {"conflict": 1}))
        (conflict,) = plan.conflicts
        self.assertEqual((conflict["key"], conflict["fields"]), (f"Account:{A[0]}", ["name", "website"]))
        keep, use = conflict["keep"], conflict["use"]
        self.assertEqual((keep["op"], keep["set"], keep["resolution"]), ("rebase", {}, "keep"))
        self.assertEqual((use["op"], use["set"], use["resolution"]), ("update", {"name": "Theirs", "website": "https://theirs.example.test"}, "use"))
        self.assertEqual(use["expect"], {"name": "Ours", "website": "https://ours.example.test"}, "use writes only if the CRM is still as previewed")
        self.assertEqual(keep["expect"], use["expect"])
        self.assertEqual(plan.result_counts().get("conflict_resolvable"), 1)

    def test_the_summary_names_fields_and_never_values(self):
        snap, mapper, crm = self.conflicted()
        plan = self.plan(snap, mapper, crm)
        text = json.dumps(plan.conflict_summary()) + json.dumps(plan.document())
        for needle in ("Ours", "Theirs", "example.test"):
            self.assertNotIn(needle, text)
        self.assertEqual(plan.conflict_summary()[0]["recordId"], "crm-a0")

    def test_keeping_moves_only_the_baseline_and_the_conflict_does_not_return_until_salesforce_changes_again(self):
        snap, mapper, crm = self.conflicted()
        plan = self.plan(snap, mapper, crm)
        self.emulate(plan, crm, items=[plan.conflicts[0]["keep"]])
        self.assertEqual((crm["Account"][A[0]]["name"], crm["Account"][A[0]]["website"]), ("Ours", "https://ours.example.test"))
        again = self.plan(snap, mapper, crm)
        self.assertEqual((again.items, again.conflicts, again.reasons), ([], [], {}))
        snap2, mapper2 = self.snapshot([dict(acct(0), Name="Theirs again", Website="https://theirs.example.test")], [])
        third = self.plan(snap2, mapper2, crm)
        self.assertEqual((third.items, third.reasons), ([], {"conflict": 1}), "a further Salesforce change conflicts again")
        snap3, mapper3 = self.snapshot([dict(acct(0), Name="Theirs", Website="https://theirs.example.test", Description="About, changed")], [])
        fourth = self.plan(snap3, mapper3, crm)
        self.assertEqual(fourth.reasons, {}, "a change to another field is not blocked by the earlier decision")
        self.assertEqual([sorted(i["set"]) for i in fourth.items], [["description"]])

    def test_using_salesforce_writes_its_values_and_the_second_run_is_a_no_op(self):
        snap, mapper, crm = self.conflicted()
        plan = self.plan(snap, mapper, crm)
        self.emulate(plan, crm, items=[plan.conflicts[0]["use"]])
        self.assertEqual((crm["Account"][A[0]]["name"], crm["Account"][A[0]]["website"]), ("Theirs", "https://theirs.example.test"))
        again = self.plan(snap, mapper, crm)
        self.assertEqual((again.items, again.conflicts), ([], []))

    def test_a_field_with_no_baseline_cannot_be_resolved_by_a_choice(self):
        snap, mapper, crm = self.conflicted()
        crm["Account"][A[0]]["sfSyncBase"] = stamp("Account", A[0], {"name": "Firm 0"})       # website has no baseline
        plan = self.plan(snap, mapper, crm)
        self.assertEqual((plan.conflicts, plan.reasons), ([], {"conflict": 1}))

    def test_the_choices_are_bound_into_the_digest(self):
        snap, mapper, crm = self.conflicted()
        a = self.plan(snap, mapper, copy.deepcopy(crm))
        self.assertEqual(a.digest, self.plan(snap, mapper, copy.deepcopy(crm)).digest)
        moved = copy.deepcopy(crm)
        moved["Account"][A[0]]["name"] = "Ours but edited again"
        self.assertNotEqual(self.plan(snap, mapper, moved).digest, a.digest)
        self.assertEqual(a.document()["conflicts"][0]["fields"], ["name", "website"])

    def test_a_resolution_cannot_move_an_ermowned_or_createonly_field(self):
        snap, mapper, crm = self.conflicted()
        crm["Account"][A[0]].update(firmGroupId="g1", identityStatus="active", successorId=None)
        plan = self.plan(snap, mapper, crm)
        for choice in ("keep", "use"):
            self.assertLessEqual(set(plan.conflicts[0][choice]["set"]), {"name", "website"})


class TestSourceBinding(Base):
    def test_a_record_stamped_by_another_source_is_held_and_one_with_no_source_is_adopted(self):
        row = acct(0)
        snap0, mapper = self.snapshot([row], [])
        snap, mapper = self.snapshot([dict(row, Name="Renamed")], [])
        for stamped, current, held in ((None, "SRC-A", False), ("SRC-A", "SRC-A", False), ("SRC-A", "SRC-B", True), ("SRC-A", None, True)):
            with self.subTest(stamped=stamped, current=current):
                rec = self.imported("Account", mapper, row, "crm-a0")
                rec["sfSyncBase"] = stamp("Account", A[0], {"name": row["Name"], "website": row["Website"]}, source=stamped)
                plan = self.plan(snap, mapper, {"Account": {A[0]: rec}, "Contact": {}}, source=current)
                if held:
                    self.assertEqual((plan.items, plan.reasons), ([], {"source_changed": 1}))
                else:
                    self.assertEqual([i["set"] for i in plan.items], [{"name": "Renamed"}])

    def test_the_source_is_in_the_digest_header(self):
        snap, mapper = self.snapshot([acct(0)], [])
        self.assertNotEqual(self.plan(snap, mapper, source="SRC-A").digest, self.plan(snap, mapper, source="SRC-B").digest)
        self.assertEqual(self.plan(snap, mapper, source="SRC-A").header["source"], "SRC-A")


class TestScope(Base):
    def test_deletions_are_flagged_never_planned(self):
        snap, mapper = self.snapshot([acct(0, IsDeleted=True), acct(1)], [])
        crm = {"Account": {A[0]: self.imported("Account", mapper, acct(0), "crm-a0"), A[1]: self.imported("Account", mapper, acct(1), "crm-a1")}, "Contact": {}}
        plan = self.plan(snap, mapper, crm)
        self.assertEqual(plan.items, [])
        self.assertEqual(plan.counts.get("deleted_in_salesforce"), 1)

    def test_absence_is_counted_in_a_full_comparison_and_never_acted_on(self):
        snap, mapper = self.snapshot([acct(0)], [])
        crm = {"Account": {A[0]: self.imported("Account", mapper, acct(0), "crm-a0"), A[5]: self.imported("Account", mapper, acct(5), "crm-a5")}, "Contact": {}}
        full = self.plan(snap, mapper, crm)
        self.assertEqual((full.counts.get("absent_from_snapshot"), full.items), (1, []))
        inc = self.plan(snap, mapper, crm, mode="incremental", mark="2026-11-20 09:00:00")
        self.assertNotIn("absent_from_snapshot", inc.counts)

    def test_incremental_reads_only_what_changed_since_the_checkpoint(self):
        old, new = "2026-11-01T10:00:00.000+0000", "2026-11-25T10:00:00.000+0000"
        snap, mapper = self.snapshot([acct(0, SystemModstamp=old), acct(1, SystemModstamp=new)], [])
        inc = self.plan(snap, mapper, mode="incremental", mark="2026-11-20 00:00:00")
        self.assertEqual(([i["sfId"] for i in inc.items], inc.header["mode"]), ([A[1]], "incremental"))
        self.assertEqual(self.plan(snap, mapper, mode="incremental", mark=None).header["mode"], "full")
        self.assertEqual(len(self.plan(snap, mapper, mode="full", mark="2026-11-20 00:00:00").items), 2)

    def test_the_checkpoint_never_passes_a_held_record(self):
        snap, mapper = self.snapshot([acct(0, SystemModstamp="2026-11-21T10:00:00.000+0000", ParentId=A[6]),
                                      acct(1, SystemModstamp="2026-11-25T10:00:00.000+0000")], [])
        plan = self.plan(snap, mapper)
        self.assertEqual(plan.watermark_out, "2026-11-21 10:00:00")
        clean, mapper = self.snapshot([acct(1, SystemModstamp="2026-11-25T10:00:00.000+0000")], [])
        self.assertEqual(self.plan(clean, mapper).watermark_out, "2026-11-25 10:00:00")


class TestDigest(Base):
    def test_the_digest_binds_the_snapshot_the_plan_and_the_current_state(self):
        snap, mapper = self.snapshot([acct(0, Name="New name")], [])
        row = acct(0)
        crm = {"Account": {A[0]: self.imported("Account", mapper, row, "crm-a0")}, "Contact": {}}
        a, b = self.plan(snap, mapper, copy.deepcopy(crm)), self.plan(snap, mapper, copy.deepcopy(crm))
        self.assertEqual(a.digest, b.digest)
        moved = copy.deepcopy(crm)
        moved["Account"][A[0]]["website"] = "https://changed-here.example.test"
        self.assertNotEqual(self.plan(snap, mapper, moved).digest, a.digest)
        other, mapper2 = self.snapshot([acct(0, Name="A different name")], [])
        self.assertNotEqual(self.plan(other, mapper2, copy.deepcopy(crm)).header["snapshot"], a.header["snapshot"])

    def test_no_record_content_is_in_the_plan_document(self):
        snap, mapper = self.snapshot([acct(0, Name="Secret Firm Name", Website="https://secret.example.test"), acct(1)], [cont(0, account=1, LastName="Secretname")])
        text = json.dumps(self.plan(snap, mapper).document())
        for needle in ("Secret", "secret", "Secretname", "example.test"):
            self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
