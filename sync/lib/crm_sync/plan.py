"""The preview: what a sealed snapshot would change, decided record by record.

Pure functions over data the caller has read: the snapshot's rows, the CRM's firms and contacts, the users, the
Salesforce ids deleted here. Nothing in this module writes, reads a file, or contacts a service.

The rule for a record that already exists is a three-way comparison of each Salesforce-owned field:

    theirs  what the snapshot holds now
    ours    what the CRM holds now
    base    a hash of what the last successful sync imported (kept on the record, written with the data)

    ours == theirs                       nothing to do (the baseline is refreshed if it does not say so)
    ours == base, theirs != base         Salesforce changed it: apply
    theirs == base, ours != base         a local edit: keep it, change nothing
    all three differ                     a conflict: the whole record is held, unless the administrator resolves it
                                         (see ``conflicts``): keep the CRM's value, or take Salesforce's, record by record
    no baseline for the field, differing the record is held (it cannot be told which side moved)
    a baseline written by another mapping, or by another declared source, holds the record (one written before sources
    declared an identity carries none, and is adopted by the first identified apply: the field hashes still guard it)

A record held for any reason is never written, never guessed, and keeps the checkpoint from moving past it.
Nothing here deletes, groups, re-parents or writes to Salesforce. Firms and contacts are matched by Salesforce id only.
"""

from crm_load.engine import EspoContext, soft_deleted_ids
from crm_load.mapping import blank, check_shape, espo_datetime, text as mtext
from crm_load.errors import LoadError

from .canon import canon, digest, field_hash

ENTITIES = ("Account", "Contact")
LINK = {"Account": ("parentId", "ParentId", "Account"), "Contact": ("accountId", "AccountId", "Account")}
HOLD_REASONS = ("conflict", "no_baseline", "mapping_changed", "source_changed", "duplicate_id", "shape", "required", "value_too_long",
                "parent_unresolved", "account_unresolved", "account_inactive", "deleted_here")


def modstamp(row):
    """The row's SystemModstamp as 'YYYY-MM-DD HH:MM:SS' UTC, or None."""
    try:
        return espo_datetime(row.get("SystemModstamp"))
    except (ValueError, TypeError):
        return None


def parse_stamp(raw):
    import json
    try:
        doc = json.loads(raw) if raw else None
    except (ValueError, TypeError):
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("f"), dict) else None


class Plan:
    def __init__(self, header):
        self.header = header
        self.items = []
        self.counts = {}
        self.reasons = {}
        self.held_stamps = []
        self.max_stamp = None
        self.conflicts = []

    def count(self, key, n=1):
        self.counts[key] = self.counts.get(key, 0) + n

    def hold(self, reason, stamp=None):
        self.reasons[reason] = self.reasons.get(reason, 0) + 1
        self.count("held")
        if stamp:
            self.held_stamps.append(stamp)

    @property
    def watermark_out(self):
        out = self.max_stamp or self.header.get("watermarkIn")
        if self.held_stamps and out and min(self.held_stamps) < out:
            out = min(self.held_stamps)
        return out

    def fingerprint(self, item):
        sf = item["sfId"]
        return {
            "entity": item["entity"], "sfId": sf, "op": item["op"], "id": item.get("id"),
            "set": {f: field_hash(sf, f, v, f in item.get("text", ())) for f, v in sorted(item["set"].items())},
            "expect": {f: field_hash(sf, f, v, f in item.get("text", ())) for f, v in sorted(item["expect"].items())},
            "base": dict(sorted(item["base"].items())), "link": item.get("link"), "resolution": item.get("resolution"),
        }

    def fingerprints(self):
        return sorted((self.fingerprint(i) for i in self.items), key=lambda f: (f["entity"], f["sfId"]))

    def conflict_fingerprints(self):
        """What each conflict would do under each choice, as hashes: the choice the administrator makes is bound to this."""
        return sorted(({"key": c["key"], "fields": c["fields"], "keep": self.fingerprint(c["keep"]), "use": self.fingerprint(c["use"])}
                       for c in self.conflicts), key=lambda c: c["key"])

    def document(self):
        return dict(self.header, items=self.fingerprints(), conflicts=self.conflict_fingerprints(), watermarkOut=self.watermark_out)

    @property
    def digest(self):
        return digest(self.document())

    def result_counts(self):
        out = dict(self.counts)
        out["planned"] = len(self.items)
        for op in ("create", "update", "rebase"):
            out[op] = sum(1 for i in self.items if i["op"] == op)
        if self.conflicts:
            out["conflict_resolvable"] = len(self.conflicts)
        return out

    def conflict_summary(self, limit=40):
        """For the administrator: which records conflict, on which fields. Names only, never a value."""
        return [{"key": c["key"], "entity": c["entity"], "recordId": c["id"], "fields": c["fields"]}
                for c in sorted(self.conflicts, key=lambda c: c["key"])[:limit]]


def compare_existing(entity, sf_id, attrs, record, fields, text_attrs, mapping_version, source=None):
    """The three-way comparison of one existing record. Returns (kind, item, kept) with kind one of
    unchanged | rebase | update | conflict | no_baseline | mapping_changed | source_changed; ``kept`` counts local edits
    left alone. For a conflict ``item`` is not a change: it is {"fields": [...], "keep": item, "use": item}, what the
    record would do if the administrator chose to keep the CRM's values or to take Salesforce's (or None when a
    field also lacks a baseline, which cannot be resolved safely)."""
    stamp = parse_stamp(record.get("sfSyncBase"))
    if stamp is not None and stamp.get("mapping") != mapping_version:
        return "mapping_changed", None, 0
    if stamp is not None and stamp.get("s") is not None and stamp.get("s") != source:
        return "source_changed", None, 0    # a record stamped by another source is never compared with this one
    base = stamp["f"] if stamp else {}
    new_base, sets, expect = {}, {}, {}
    kept = 0
    ambiguous = conflict = needs_base = False
    clashes = []
    for f in fields:
        text = f in text_attrs
        theirs, ours = attrs.get(f), record.get(f)
        t_hash, o_hash = field_hash(sf_id, f, theirs, text), field_hash(sf_id, f, ours, text)
        known = base.get(f)
        if t_hash == o_hash:
            new_base[f] = t_hash
            needs_base = needs_base or known != t_hash
        elif known is None:
            ambiguous = True
        elif o_hash == known:
            sets[f], expect[f], new_base[f] = theirs, ours, t_hash
        elif t_hash == known:
            kept += 1
        else:
            conflict = True
            clashes.append((f, theirs, ours, t_hash))
    if conflict:
        if ambiguous:
            return "conflict", None, kept
        return "conflict", _resolutions(entity, sf_id, record, sets, expect, new_base, clashes, text_attrs, mapping_version), kept
    if ambiguous:
        return "no_baseline", None, kept
    if not sets and not needs_base:
        return "unchanged", None, kept
    item = {"entity": entity, "sfId": sf_id, "op": "update" if sets else "rebase", "id": record["id"], "set": sets,
            "expect": expect, "base": new_base, "mapping": mapping_version,
            "text": [f for f in sets if f in text_attrs]}
    return item["op"], item, kept


def _resolutions(entity, sf_id, record, sets, expect, new_base, clashes, text_attrs, mapping_version):
    """The two things the administrator may choose for a conflicting record. Neither touches a field the CRM
    owns. Keep: the CRM's values stay and the baseline moves to Salesforce's (so only a further Salesforce change
    conflicts again). Use: the Salesforce values are written over the CRM's, each only if still as previewed."""
    def item(op_sets, op_expect, choice):
        base = dict(new_base)
        for f, _theirs, _ours, t_hash in clashes:
            base[f] = t_hash
        return {"entity": entity, "sfId": sf_id, "op": "update" if op_sets else "rebase", "id": record["id"], "set": op_sets,
                "expect": op_expect, "base": base, "mapping": mapping_version, "resolution": choice,
                "text": [f for f in op_sets if f in text_attrs]}

    keep_expect = dict(expect, **{f: ours for f, _t, ours, _h in clashes})
    use_sets = dict(sets, **{f: theirs for f, theirs, _o, _h in clashes})
    return {"fields": sorted(f for f, *_ in clashes), "keep": item(dict(sets), keep_expect, "keep"),
            "use": item(use_sets, dict(keep_expect), "use")}


def build_plan(snapshot, mapper, mapping, ownership, crm, users, deleted_here, mode, watermark_in, overlap=900, source=None):
    """The plan for one snapshot against the CRM as read. See the module docstring for the rule."""
    mversion = mapping["mappingVersion"]
    window = None
    effective = "full"
    if mode == "incremental" and watermark_in:
        effective = "incremental"
        window = _shift(watermark_in, -int(overlap))
    plan = Plan({"snapshot": snapshot.manifest_sha256, "mapping": mversion, "ownership": ownership.version,
                 "mode": effective, "watermarkIn": watermark_in if effective == "incremental" else None, "source": source})
    header_source = source
    plan.count("source_rows", sum(len(snapshot.rows(e)) for e in ENTITIES if snapshot.has(e)))
    text_attrs = {e: set(mapping.get("textAttributes", {}).get(e, ())) for e in ENTITIES}
    limits = {e: dict(mapping.get("maxLength", {}).get(e, {})) for e in ENTITIES}
    required = {e: set(mapping.get("requiredAttributes", {}).get(e, ())) for e in ENTITIES}
    required["Contact"] |= {"lastName"}
    ctx = EspoContext({"User": users, "Account": crm["Account"], "Contact": crm["Contact"], "ServiceType": {}},
                      soft_deleted_ids(snapshot))

    rows = {e: _usable(snapshot, e, mapping, plan, window) for e in ENTITIES}
    creatable = {"Account": {}, "Contact": {}}
    for entity in ENTITIES:
        for row, stamp in rows[entity]:
            sf = row["Id"]
            if sf in crm[entity]:
                continue
            attrs = _attrs(mapper, entity, row, ctx)
            if sf in deleted_here.get(entity, ()):
                plan.hold("deleted_here", stamp)
            elif any(blank(attrs.get(a)) for a in required[entity]):
                plan.hold("required", stamp)
            elif any(isinstance(attrs.get(a), str) and len(attrs[a].strip()) > n for a, n in limits[entity].items()):
                plan.hold("value_too_long", stamp)
            else:
                creatable[entity][sf] = (row, attrs, stamp)

    resolved = _resolve_accounts(creatable["Account"], crm["Account"])
    for sf, (row, attrs, stamp) in creatable["Account"].items():
        if sf in resolved:
            plan.items.append(_create_item("Account", sf, attrs, row, ownership, mversion, text_attrs, crm))
        else:
            plan.hold("parent_unresolved", stamp)
    for sf, (row, attrs, stamp) in creatable["Contact"].items():
        acct = row.get("AccountId")
        if blank(acct):
            link = None
        elif acct in crm["Account"]:
            if crm["Account"][acct].get("identityStatus") not in (None, "", "active"):
                plan.hold("account_inactive", stamp)
                continue
            link = acct
        elif acct in resolved and acct in creatable["Account"]:
            link = acct
        else:
            plan.hold("account_unresolved", stamp)
            continue
        item = _create_item("Contact", sf, attrs, row, ownership, mversion, text_attrs, crm, link=link)
        plan.items.append(item)

    for entity in ENTITIES:
        fields = ownership.salesforce(entity)
        for row, stamp in rows[entity]:
            sf = row["Id"]
            record = crm[entity].get(sf)
            if record is None:
                continue
            attrs = _attrs(mapper, entity, row, ctx)
            use = [f for f in fields if f in attrs and not (entity == "Contact" and f == "title" and not record.get("accountId"))]
            kind, item, kept = compare_existing(entity, sf, attrs, record, use, text_attrs[entity], mversion, header_source)
            if kept:
                plan.count("local_edit_kept")
            for deferred in ("emailAddress", "phoneNumber"):
                if deferred in attrs and deferred in record and not _same(deferred, attrs[deferred], record[deferred]):
                    plan.count("createonly_differs")
                    break
            if kind == "unchanged":
                plan.count("unchanged")
            elif kind == "conflict":
                plan.hold("conflict", stamp)
                if item:
                    plan.conflicts.append(dict(item, key=f"{entity}:{sf}", entity=entity, sfId=sf, id=record["id"]))
            elif kind in ("no_baseline", "mapping_changed", "source_changed"):
                plan.hold(kind, stamp)
            else:
                plan.items.append(item)

    for entity in ENTITIES:
        if not snapshot.has(entity):
            continue
        seen = {r["Id"] for r in snapshot.rows(entity)}
        for r in snapshot.soft_deleted(entity):
            if r["Id"] in crm[entity] and _unique(snapshot, entity, r["Id"]):
                plan.count("deleted_in_salesforce")
        if effective == "full":
            plan.count("absent_from_snapshot", sum(1 for sf in crm[entity] if sf not in seen))
    return plan


def order_items(plan):
    """Parents before children: firm creates in dependency order, firm changes, contact creates, contact changes."""
    return order_list(plan.items)


def order_list(items):
    depth = {}
    by_sf = {i["sfId"]: i for i in items if i["entity"] == "Account" and i["op"] == "create"}

    def level(sf):
        if sf not in depth:
            parent = (by_sf[sf].get("link") or {}).get("sfId")
            depth[sf] = 0 if parent not in by_sf else level(parent) + 1
        return depth[sf]

    def key(i):
        if i["entity"] == "Account" and i["op"] == "create":
            return (0, level(i["sfId"]), i["sfId"])
        if i["entity"] == "Account":
            return (1, 0, i["sfId"])
        return (2 if i["op"] == "create" else 3, 0, i["sfId"])

    return sorted(items, key=key)


# ---------------------------------------------------------------------------------------------- helpers
def _same(attr, a, b):
    from crm_load.engine import same_value
    return same_value(attr, a, b)


def _shift(stamp, seconds):
    from datetime import datetime, timedelta
    return (datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S") + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def _unique(snapshot, entity, sf):
    return sum(1 for r in snapshot.rows(entity) if r["Id"] == sf) == 1


def _usable(snapshot, entity, mapping, plan, window):
    """The current rows to consider, as (row, modstamp) pairs: not duplicated, well formed, inside the window."""
    if not snapshot.has(entity):
        return []
    every = snapshot.rows(entity)
    seen, dup = set(), set()
    for r in every:
        (dup if r["Id"] in seen else seen).add(r["Id"])
    out = []
    for r in every:
        if r.get("IsDeleted") is True:
            continue
        stamp = modstamp(r)
        if window is not None and stamp is not None and stamp < window:
            continue
        plan.count("considered")
        if stamp and (plan.max_stamp is None or stamp > plan.max_stamp):
            plan.max_stamp = stamp
        if r["Id"] in dup:
            plan.hold("duplicate_id", stamp)
            continue
        try:
            check_shape(entity, r, mapping)
        except LoadError:
            plan.hold("shape", stamp)
            continue
        out.append((r, stamp))
    return out


def _attrs(mapper, entity, row, ctx):
    if entity == "Account":
        attrs, _ = mapper.account(row, ctx)
    else:
        attrs, _ = mapper.contact(row, ctx)
        # The mapper drops the title of a contact whose firm is not in the CRM yet; the firm is linked later.
        attrs["title"] = mtext(row.get("Title"))
    return attrs


def _resolve_accounts(creatable, existing):
    """Creatable firms whose head-office chain ends in a root or a firm already in the CRM. A firm whose parent is
    missing, soft-deleted in Salesforce, or part of a loop never resolves: it is held, not created without a parent."""
    resolved = set()
    changed = True
    while changed:
        changed = False
        for sf, (row, _attrs_, _stamp) in creatable.items():
            if sf in resolved:
                continue
            parent = row.get("ParentId")
            if blank(parent) or parent in existing or parent in resolved:
                resolved.add(sf)
                changed = True
    return resolved


def _create_item(entity, sf, attrs, row, ownership, mversion, text_attrs, crm, link=None):
    owned = ownership.salesforce(entity)
    allowed = owned + [f for f in ownership.create_only(entity) if f not in ("parentId", "accountId")]
    setv = {f: attrs[f] for f in allowed if f in attrs and attrs[f] is not None}
    base = {f: field_hash(sf, f, attrs.get(f), f in text_attrs[entity]) for f in owned if f in attrs}
    item = {"entity": entity, "sfId": sf, "op": "create", "id": None, "set": setv, "expect": {}, "base": base,
            "mapping": mversion, "text": [f for f in setv if f in text_attrs[entity]]}
    if entity == "Account":
        parent = row.get("ParentId")
        link = None if blank(parent) else parent
    if link is not None:
        field = LINK[entity][0]
        known = crm["Account"].get(link)
        item["link"] = {"field": field, "sfId": link, "id": known["id"] if known else None}
    return item
