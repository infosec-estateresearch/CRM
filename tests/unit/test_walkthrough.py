"""CRM-INT-001 unit tests: the Product Owner walkthrough data and files are synthetic, named, and agree with the File email page."""

import importlib.util
import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def load_seed():
    spec = importlib.util.spec_from_file_location("seed_walkthrough", os.path.join(REPO, "scripts", "seed_walkthrough.py"))
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    spec.loader.exec_module(module)
    return module


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestWalkthroughData(unittest.TestCase):
    def test_every_record_is_named_demo_and_every_address_is_reserved(self):
        seed = load_seed()
        self.assertTrue(seed.GROUP.startswith("Demo"))
        for firm in seed.FIRMS:
            self.assertTrue(firm["name"].startswith("Demo"), firm)
        for enquiry in seed.ENQUIRIES:
            self.assertTrue(enquiry["name"].startswith("Demo"), enquiry)
        for contact in seed.CONTACTS:
            self.assertRegex(contact["email"], r"@[a-z0-9.-]+\.example\.test$")
            self.assertIn(contact["firm"], [f["name"] for f in seed.FIRMS])

    def test_the_seed_never_changes_or_deletes_anything(self):
        text = read("scripts", "seed_walkthrough.py")
        self.assertNotRegex(text, r'"(PUT|DELETE)"|client\.(delete|update)\(')
        self.assertIn("--dry-run", text)

    def test_the_sample_sender_of_the_page_is_a_demo_contact(self):
        seed = load_seed()
        page = read("client", "custom", "src", "views", "email-filing", "index.js")
        sender = re.search(r"From: Alex Sample <([^>]+)>", page).group(1)
        self.assertIn(sender, [c["email"] for c in seed.CONTACTS])

    def test_the_eml_files_are_synthetic_complete_and_each_has_its_own_message_id(self):
        folder = os.path.join(REPO, "docs", "walkthrough", "eml")
        ids = []
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), "rb") as fh:
                raw = fh.read().decode("utf-8")
            self.assertIn("\r\n\r\n", raw, name)
            self.assertNotIn("\n", raw.replace("\r\n", ""), f"{name}: CRLF line ends")
            for header in ("From:", "To:", "Subject:", "Date:"):
                self.assertIn("\r\n" + header, "\r\n" + raw, f"{name} lacks {header}")
            ids += re.findall(r"^Message-ID: <([^>]+)>", raw, re.M)
            for address in re.findall(r"[\w.+-]+@([\w.-]+)", raw.split("\r\n\r\n")[0]):
                self.assertTrue(address.endswith(".test"), f"{name}: {address} is not a reserved domain")
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)

    def test_the_guide_names_files_and_the_tab_that_exist(self):
        guide = read("docs", "PO-WALKTHROUGH.md")
        for name in os.listdir(os.path.join(REPO, "docs", "walkthrough", "eml")):
            self.assertIn(name, guide) if name.startswith("01") else None
        self.assertIn("File email", guide)
        self.assertTrue(os.path.exists(os.path.join(REPO, "scripts", "seed_walkthrough.py")))


if __name__ == "__main__":
    unittest.main()
