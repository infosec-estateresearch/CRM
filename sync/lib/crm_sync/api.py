"""The sync routes of the CRM (SalesforceSync/<action>), spoken by the processor account only.

Each call returns (status, document or None). A reply the processor never saw is retried: the server treats a repeated
claim, item or finish for the same run as the same request (an item is stamped with its run).
"""

import time

from crm_load.errors import TransportError

PREFIX = "SalesforceSync/"


class SyncApi:
    def __init__(self, transport, sleep=time.sleep, retries=4, backoff=1.0):
        self.t = transport
        self.sleep = sleep
        self.retries = retries
        self.backoff = backoff

    def _call(self, method, action, body=None):
        attempt = 0
        while True:
            try:
                status, doc = self.t.send(method, PREFIX + action, None, body, None)
            except TransportError:
                status, doc = 0, None
            if status == 0 or status == 429 or status >= 500:
                if attempt >= self.retries:
                    return status, None
                self.sleep(self.backoff * (2 ** attempt))
                attempt += 1
                continue
            return status, doc

    def sources(self, sources):
        return self._call("POST", "sources", {"sources": sources})

    def claim(self, instance):
        return self._call("POST", "claim", {"instance": instance})

    def preview_result(self, run_id, instance, payload):
        return self._call("POST", "previewresult", dict(payload, runId=run_id, instance=instance))

    def item(self, run_id, instance, item):
        return self._call("POST", "item", dict(item, runId=run_id, instance=instance))

    def heartbeat(self, run_id, instance):
        return self._call("POST", "heartbeat", {"runId": run_id, "instance": instance})

    def finish(self, run_id, instance, payload):
        return self._call("POST", "finish", dict(payload, runId=run_id, instance=instance))

    def deleted_ids(self, entity):
        status, doc = self._call("POST", "deletedids", {"entity": entity})
        if status != 200 or not isinstance(doc, dict) or not isinstance(doc.get("sfIds"), list):
            return None
        return set(x for x in doc["sfIds"] if isinstance(x, str))
