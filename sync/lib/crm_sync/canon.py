"""How a value is compared and remembered.

A value is compared in the loader's canonical form (``as_stored`` then ``_norm``: varchar text trimmed, blank
equal to null, lists order-insensitive). What is remembered of an imported value is a short hash of that form,
keyed by the record's Salesforce id and the field, so the stored baseline holds no readable content and a hash
cannot be moved from one record or field to another.
"""

import hashlib
import json

from crm_load.engine import _norm, as_stored


def canon(value, text=False):
    return _norm(as_stored(value, text))


def field_hash(sf_id, attr, value, text=False):
    blob = json.dumps(canon(value, text), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{sf_id}\x1f{attr}\x1f{blob}".encode("utf-8")).hexdigest()[:16]


def digest(doc):
    """sha256 of a JSON document in one canonical form."""
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()
