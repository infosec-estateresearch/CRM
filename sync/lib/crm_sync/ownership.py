"""The field-ownership table: one file, read by this engine and by the server (Metadata app/syncOwnership)."""

import json
import os

TABLE = os.path.join("custom", "Espo", "Custom", "Resources", "metadata", "app", "syncOwnership.json")


class Ownership:
    def __init__(self, doc):
        self.version = doc["version"]
        self.entities = doc["entities"]

    @classmethod
    def load(cls, repo_root):
        with open(os.path.join(repo_root, TABLE), encoding="utf-8") as fh:
            return cls(json.load(fh))

    def salesforce(self, entity):
        return list(self.entities[entity]["salesforce"])

    def create_only(self, entity):
        return list(self.entities[entity]["createOnly"])
