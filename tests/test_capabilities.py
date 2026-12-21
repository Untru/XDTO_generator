"""Реестр возможностей: ни одна единица инвентаря не должна потеряться."""

import json
import unittest

from xgen import paths

REPORT = paths.DATA / "capabilities.json"
ALLOWED = {"done", "partial", "planned", "skip", "no"}


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_scripts_count(self):
        self.assertEqual(len(self.document["scripts"]), 32)
        self.assertEqual(self.document["scripts_total"], 32)

    def test_modules_count(self):
        self.assertEqual(len(self.document["modules"]), 8)
        self.assertEqual(self.document["modules_total"], 8)

    def test_unique_ids(self):
        ids = [item["id"] for item in self.document["scripts"]]
        self.assertEqual(len(ids), len(set(ids)))
        ids = [item["id"] for item in self.document["modules"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_statuses_are_known(self):
        for item in (self.document["scripts"] + self.document["modules"]
                     + self.document["not_ported"]):
            self.assertIn(item["status"], ALLOWED, item["id"])

    def test_done_and_partial_have_targets(self):
        for item in self.document["scripts"] + self.document["modules"]:
            if item["status"] in ("done", "partial"):
                self.assertTrue(item.get("target"), item["id"])
                self.assertNotEqual(item["target"], "-", item["id"])

    def test_done_targets_exist(self):
        for item in self.document["modules"]:
            if item["status"] != "done":
                continue
            target = item["target"]
            if not target.endswith(".py"):
                continue
            self.assertTrue((paths.PROJECT_ROOT / target).is_file(),
                            "%s: нет %s" % (item["id"], target))

    def test_skip_has_reason(self):
        for item in (self.document["scripts"] + self.document["modules"]
                     + self.document["not_ported"]):
            if item["status"] in ("skip", "no"):
                self.assertTrue(item.get("note"), item["id"])

    def test_priorities_cover_planned(self):
        planned = {item["id"] for item in
                   self.document["scripts"] + self.document["modules"]
                   if item["status"] == "planned"}
        covered = set()
        for group in self.document["priorities"].values():
            covered.update(group)
        missing = planned - covered
        self.assertEqual(missing, set(),
                         "в приоритетах нет: %s" % ", ".join(sorted(missing)))

    def test_every_script_has_capability(self):
        for item in self.document["scripts"]:
            self.assertTrue(item["capability"].strip(), item["id"])
            self.assertGreater(item["lines"], 0, item["id"])


if __name__ == "__main__":
    unittest.main()
