"""What the processor does with one request: publish sources, claim a run, preview it or apply it.

Everything here is counts and codes. A record's content goes from the sealed snapshot to the CRM's guarded write route and
nowhere else: not to a log, not to a file (the preview plan file holds hashes), not to the server's run record.
"""

import json
import os
import stat

from crm_load.errors import GateError, LoadError, TransportError
from crm_load.mapping import Mapper, load_json
from crm_load.names import NameParser
from crm_load.snapshot import SELFTEST_RUNS, SELFTEST_SUFFIX, open_snapshot

from . import TOOL_VERSION
from .canon import digest
from .ownership import Ownership
from .plan import ENTITIES, build_plan, order_list
import re

CRM_ATTRS = {
    "Account": ["sfId", "sfSyncBase", "identityStatus", "parentId", "assignedUserId", "sfOwnerId"],
    "Contact": ["sfId", "sfSyncBase", "identityStatus", "accountId", "assignedUserId", "sfOwnerId"],
}
OVERLAP_SECONDS = 900
SOURCE_ID = re.compile(r"\A[A-Za-z0-9._-]{1,64}\Z")


def source_id(snapshot):
    """The source the sealed manifest says it is (``source_id``), or None when it does not say. The name of the
    directory is never an identity. A source with no identity can only be compared in full and has no checkpoint."""
    value = snapshot.manifest.get("source_id")
    return value if isinstance(value, str) and SOURCE_ID.fullmatch(value) else None


def snapshot_at(snapshot):
    value = snapshot.manifest.get("t_start")
    return value[:19] if isinstance(value, str) else None


def source_name(entry, run):
    return f"{entry}.{run}"


class Runner:
    def __init__(self, api, crm, repo_root, snapshot_base, plan_base, instance, log, contract_dir=None):
        self.api, self.crm, self.repo = api, crm, repo_root
        self.base, self.plans, self.instance, self.log = snapshot_base, plan_base, instance, log
        self.contract_dir = contract_dir
        self.ownership = Ownership.load(repo_root)

    # ------------------------------------------------------------------------------------------ sources
    def listing(self):
        """{source name: path} for every <name>-selftest/run-N directly under the sync snapshot base. Only this
        directory is listed; a path is never taken from the server, only looked up here."""
        out = {}
        try:
            entries = sorted(os.listdir(self.base))
        except OSError:
            return out
        for entry in entries:
            if not entry.endswith(SELFTEST_SUFFIX) or len(entry) <= len(SELFTEST_SUFFIX):
                continue
            for run in SELFTEST_RUNS:
                path = os.path.join(self.base, entry, run)
                if os.path.isdir(path) and not os.path.islink(path):
                    out[source_name(entry, run)] = path
        return out

    def describe_sources(self):
        rows = []
        for name, path in self.listing().items():
            row = {"name": name, "eligible": False, "reason": "", "digest": "", "counts": {}, "sourceId": None, "snapshotAt": None}
            try:
                snap = open_snapshot(path)
                if snap.synthetic is not True:
                    row["reason"] = "not_synthetic"
                else:
                    row.update(eligible=True, digest=snap.manifest_sha256, sourceId=source_id(snap), snapshotAt=snapshot_at(snap),
                               counts={"account_rows": len(snap.rows("Account")) if snap.has("Account") else 0,
                                       "contact_rows": len(snap.rows("Contact")) if snap.has("Contact") else 0})
            except GateError as exc:
                row["reason"] = exc.code
            except LoadError as exc:
                row["reason"] = exc.code
            rows.append(row)
        return rows

    def publish_sources(self):
        rows = self.describe_sources()
        status, _ = self.api.sources(rows)
        self.log.event("sources", published=len(rows), eligible=sum(1 for r in rows if r["eligible"]), status=status)
        return rows

    # ------------------------------------------------------------------------------------------ one request
    def process_once(self, publish=True):
        if publish:
            self.publish_sources()
        status, doc = self.api.claim(self.instance)
        run = doc.get("run") if status == 200 and isinstance(doc, dict) else None
        if status in (401, 403):
            self.log.event("denied", status=status)      # the CRM does not accept this account: nothing is retried faster
            return "denied"
        if not run:
            if publish:                                  # the worker asks every few seconds: only the half-minute round is logged
                self.log.event("idle", status=status)
            return "idle"
        self.log.event("claimed", kind=run.get("kind"), resumed=bool(run.get("resumed")))
        try:
            return self.preview(run) if run.get("kind") == "preview" else self.apply(run)
        except LoadError as exc:
            return self._fail(run, exc.code)
        except Exception:                           # the class is not logged: a message could carry a value
            return self._fail(run, "engine_error")

    def _fail(self, run, code):
        self.log.event("run_failed", code=code)
        if run.get("kind") == "preview":
            self.api.preview_result(run["id"], self.instance, {"errorCode": code})
        else:
            self.api.finish(run["id"], self.instance, {"errorCode": code})
        return "failed"

    # ------------------------------------------------------------------------------------------ reads
    def _open(self, name):
        path = self.listing().get(name)
        if path is None:
            raise LoadError("source_unknown")
        snap = open_snapshot(path)
        if snap.synthetic is not True:
            raise LoadError("target_dev_requires_synthetic")
        return snap

    def _tools(self, snapshot):
        mapping = load_json("mapping.json", self.contract_dir)
        mapper = Mapper(mapping, load_json("lead_source_map.json", self.contract_dir),
                        NameParser(load_json("name_patterns.json", self.contract_dir)["patterns"]), snapshot.as_of,
                        snapshot.t_start, synthetic=True)
        return mapping, mapper

    def _read_crm(self):
        crm = {}
        for entity in ENTITIES:
            fields = list(dict.fromkeys(CRM_ATTRS[entity] + self.ownership.salesforce(entity)
                                        + [f for f in self.ownership.create_only(entity) if f != "phoneNumberData"]))
            crm[entity] = {r["sfId"]: r for r in self.crm.list_all(entity, fields, key="sfId")}
        users = {r["sfId"]: r for r in self.crm.list_all("User", ["sfId"], key="sfId")}
        deleted = {}
        for entity in ENTITIES:
            ids = self.api.deleted_ids(entity)
            if ids is None:
                raise LoadError("deleted_ids_unavailable")
            deleted[entity] = ids
        return crm, users, deleted

    def _plan(self, snapshot, mode, watermark_in):
        mapping, mapper = self._tools(snapshot)
        crm, users, deleted = self._read_crm()
        plan = build_plan(snapshot, mapper, mapping, self.ownership, crm, users, deleted, mode, watermark_in,
                          OVERLAP_SECONDS, source_id(snapshot))
        return plan, mapping, crm

    # ------------------------------------------------------------------------------------------ preview
    def preview(self, run):
        snapshot = self._open(run["sourceName"])
        if source_id(snapshot) != (run.get("sourceId") or None):
            raise LoadError("source_changed")           # the source is not the one the administrator chose
        self.api.heartbeat(run["id"], self.instance)
        plan, mapping, _ = self._plan(snapshot, run.get("mode") or "incremental", run.get("watermarkIn"))
        plan_digest = plan.digest
        self._write_plan(run["id"], plan.document(), plan_digest)
        counts = plan.result_counts()
        counts["mode_incremental"] = 1 if plan.header["mode"] == "incremental" else 0
        status, _ = self.api.preview_result(run["id"], self.instance, {
            "previewDigest": plan_digest, "snapshotDigest": snapshot.manifest_sha256,
            "mappingVersion": mapping["mappingVersion"], "ownershipVersion": self.ownership.version,
            "counts": counts, "reasons": plan.reasons, "conflicts": plan.conflict_summary(),
            "sourceId": source_id(snapshot), "snapshotAt": snapshot_at(snapshot)})
        self.log.event("previewed", planned=counts["planned"], held=counts.get("held", 0), status=status)
        return "previewed"

    def _plan_path(self, run_id):
        return os.path.join(self.plans, run_id, "plan.json")

    def _write_plan(self, run_id, document, plan_digest):
        folder = os.path.join(self.plans, run_id)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        fd = os.open(self._plan_path(run_id), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"digest": plan_digest, "document": document, "tool": TOOL_VERSION}, fh, sort_keys=True)

    def _read_plan(self, run_id):
        path = self._plan_path(run_id)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            raise LoadError("plan_missing") from None
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                raise LoadError("plan_unreadable")
            try:
                return json.load(fh)["document"]
            except (ValueError, KeyError, TypeError):
                raise LoadError("plan_unreadable") from None

    # ------------------------------------------------------------------------------------------ apply
    def apply(self, run):
        run_id = run["id"]
        snapshot = self._open(run["sourceName"])
        if snapshot.manifest_sha256 != run.get("snapshotDigest"):
            raise LoadError("snapshot_changed")
        if source_id(snapshot) != (run.get("sourceId") or None):
            raise LoadError("source_changed")
        document = self._read_plan(run.get("previewRunId") or "")
        if digest(document) != run.get("previewDigest"):
            raise LoadError("preview_mismatch")
        if document["mapping"] != run.get("mappingVersion") or document["ownership"] != run.get("ownershipVersion") \
                or document["ownership"] != self.ownership.version:
            raise LoadError("preview_mismatch")
        self.api.heartbeat(run_id, self.instance)
        plan, mapping, crm = self._plan(snapshot, document["mode"], document["watermarkIn"])
        if mapping["mappingVersion"] != document["mapping"]:
            raise LoadError("mapping_changed")
        planned = {(f["entity"], f["sfId"]): f for f in document["items"]}
        held = {}
        created = {}
        todo = []
        candidates = list(plan.items)
        # What the administrator chose for each conflict. Only a conflict that is still exactly what the preview showed
        # is resolved; the choice is sent with the item and the server checks it against what was confirmed.
        chosen = {c["key"]: c for c in document.get("conflicts", [])}
        fresh_conflicts = {c["key"]: c for c in plan.conflicts}
        for key, choice in sorted((run.get("resolutions") or {}).items()):
            wanted, now = chosen.get(key), fresh_conflicts.get(key)
            if choice not in ("keep", "use") or wanted is None:
                held["resolution_unknown"] = held.get("resolution_unknown", 0) + 1
                continue
            planned[(now["entity"], now["sfId"]) if now else tuple(key.split(":", 1))] = wanted[choice]
            if now is not None and plan.fingerprint(now[choice]) == wanted[choice]:
                candidates.append(now[choice])
        # (created ids of an interrupted earlier attempt are picked up below, from the CRM)
        for item in order_list(candidates):
            key = (item["entity"], item["sfId"])
            if key in planned and plan.fingerprint(item) == planned[key]:
                todo.append(item)
        sent = {(i["entity"], i["sfId"]) for i in todo}
        # An item this very run already wrote (it was restarted part-way) is on the record's stamp: done, not changed.
        done = {k for k in planned if k not in sent and _stamped_by(crm[k[0]].get(k[1]), run_id)}
        for key in done:
            if planned[key]["op"] == "create":
                created[key[1]] = crm[key[0]][key[1]]["id"]
        held["changed_after_preview"] = sum(1 for k in planned if k not in sent and k not in done)
        for item in todo:
            body = {"entity": item["entity"], "op": item["op"], "sfId": item["sfId"], "id": item.get("id"),
                    "set": dict(item["set"]), "expect": item["expect"], "base": item["base"], "mapping": item["mapping"]}
            if item.get("resolution"):
                body["resolution"] = item["resolution"]
            link = item.get("link")
            if link:
                parent = link.get("id") or created.get(link["sfId"])
                if not parent:
                    held["parent_not_created"] = held.get("parent_not_created", 0) + 1
                    continue
                body["set"][link["field"]] = parent
            status, doc = self.api.item(run_id, self.instance, body)
            if status == 409 or status == 403:
                raise LoadError("run_not_held")
            if status != 200 or not isinstance(doc, dict):
                held["request_failed"] = held.get("request_failed", 0) + 1
                continue
            if item["op"] == "create" and doc.get("result") in ("applied", "already") and doc.get("id"):
                created[item["sfId"]] = doc["id"]
        status, _ = self.api.finish(run_id, self.instance, {
            "held": {k: v for k, v in held.items() if v}, "watermarkOut": document.get("watermarkOut")})
        self.log.event("applied", items=len(todo), held=sum(held.values()), status=status)
        return "applied"


def _stamped_by(record, run_id):
    try:
        stamp = json.loads(record.get("sfSyncBase") or "") if record else None
    except (ValueError, TypeError):
        return False
    return isinstance(stamp, dict) and stamp.get("run") == run_id
