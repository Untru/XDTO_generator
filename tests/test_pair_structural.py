"""Тесты MergeSettings.xml (I10) и структурных парных кейсов."""

import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from xgen import cli
from xgen.pair import merge, structural
from xgen.verify import pair as pair_verify


def _extract_uuid(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig")
    match = re.search(r'uuid="([0-9a-f-]{36})"', text)
    assert match is not None
    return match.group(1)


def _child_attr_names(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    return re.findall(r"<Attribute\b[^>]*>.*?<Name>([^<]+)</Name>", text, re.S)


def _xml_elem(path: Path) -> ET.Element:
    return ET.fromstring(path.read_text(encoding="utf-8-sig"))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class MergeSettings(unittest.TestCase):
    def test_valid_xml_and_options(self):
        xml = merge.merge_settings_xml(
            "MainCfg", "SecondCfg",
            objects=["Catalog.Test1"],
            rule="MergePrioritizingSecondConfiguration",
            allow_deletion=True,
            object_order="GetFromSecondConfiguration")
        root = ET.fromstring(xml)
        self.assertEqual(root.attrib["version"], merge.MERGE_SETTINGS_VERSION)
        self.assertNotIn("platformVersion", root.attrib)
        ns = {"s": merge.MERGE_NS}
        self.assertEqual(
            root.findtext("s:Parameters/s:AllowMainConfigurationObjectDeletion",
                          namespaces=ns),
            "true")
        obj = root.find("s:Objects/s:Object", namespaces=ns)
        self.assertEqual(obj.attrib["fullName"], "Catalog.Test1")
        self.assertEqual(
            obj.findtext("s:MergeRule", namespaces=ns),
            "MergePrioritizingSecondConfiguration")
        self.assertEqual(
            obj.findtext("s:ObjectOrder", namespaces=ns),
            "GetFromSecondConfiguration")

    def test_rejects_invalid_rule(self):
        with self.assertRaises(merge.MergeVerifyError):
            merge.merge_settings_xml("A", "B", rule="BadRule")


class StructuralPairs(unittest.TestCase):
    def test_build_all_six_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "struct"
            built = structural.build_all("Catalog", dst, xml_version="2.20")
            self.assertEqual(
                set(built["cases"]),
                {"rename", "collision", "child-add", "child-remove",
                 "child-reorder", "extension-adopted"})

            # rename: общий uuid, разные имена и файлы.
            ren = json.loads(
                (dst / "rename" / "pair.json").read_text(encoding="utf-8"))
            left_name = ren["object"]["name"]
            right_name = ren["object"]["right_name"]
            self.assertNotEqual(left_name, right_name)
            left_xml = dst / "rename" / "left" / "Catalogs" / ("%s.xml" % left_name)
            right_xml = dst / "rename" / "right" / "Catalogs" / ("%s.xml" % right_name)
            self.assertEqual(_extract_uuid(left_xml), _extract_uuid(right_xml))

            # collision: одинаковое имя, разные uuid.
            col = json.loads(
                (dst / "collision" / "pair.json").read_text(encoding="utf-8"))
            col_name = col["object"]["name"]
            self.assertEqual(col_name, col["object"]["right_name"])
            self.assertEqual(
                col["identity"],
                {"uuid": "own", "name": "shared", "child_uuids": "own"})
            self.assertEqual(col["compare_mapping"], "ByObjectName")
            col_left = dst / "collision" / "left" / "Catalogs" / ("%s.xml" % col_name)
            col_right = dst / "collision" / "right" / "Catalogs" / ("%s.xml" % col_name)
            self.assertNotEqual(_extract_uuid(col_left), _extract_uuid(col_right))
            self.assertEqual(_extract_uuid(col_left), col["object"]["uuid"])
            self.assertEqual(_extract_uuid(col_right), col["object"]["right_uuid"])

            # child-add: [Attribute1] -> [Attribute1, Attribute2].
            add_doc = json.loads(
                (dst / "child-add" / "pair.json").read_text(encoding="utf-8"))
            add_name = add_doc["object"]["name"]
            self.assertEqual(
                _child_attr_names(dst / "child-add" / "left" / "Catalogs" / ("%s.xml" % add_name)),
                ["Attribute1"])
            self.assertEqual(
                _child_attr_names(dst / "child-add" / "right" / "Catalogs" / ("%s.xml" % add_name)),
                ["Attribute1", "Attribute2"])

            # child-remove: [Attribute1, Attribute2] -> [Attribute1].
            rem_doc = json.loads(
                (dst / "child-remove" / "pair.json").read_text(encoding="utf-8"))
            rem_name = rem_doc["object"]["name"]
            self.assertEqual(
                _child_attr_names(dst / "child-remove" / "left" / "Catalogs" / ("%s.xml" % rem_name)),
                ["Attribute1", "Attribute2"])
            self.assertEqual(
                _child_attr_names(dst / "child-remove" / "right" / "Catalogs" / ("%s.xml" % rem_name)),
                ["Attribute1"])
            self.assertTrue(rem_doc["expected_merge"]["allow_deletion"])

            # child-reorder: [Attribute1, Attribute2] -> [Attribute2, Attribute1].
            ord_doc = json.loads(
                (dst / "child-reorder" / "pair.json").read_text(encoding="utf-8"))
            ord_name = ord_doc["object"]["name"]
            self.assertEqual(
                _child_attr_names(dst / "child-reorder" / "left" / "Catalogs" / ("%s.xml" % ord_name)),
                ["Attribute1", "Attribute2"])
            self.assertEqual(
                _child_attr_names(dst / "child-reorder" / "right" / "Catalogs" / ("%s.xml" % ord_name)),
                ["Attribute2", "Attribute1"])
            self.assertEqual(
                ord_doc["expected_merge"]["object_order"],
                "GetFromSecondConfiguration")

            # extension-adopted: общий uuid расширения и заимствованных объектов,
            # единственная дельта — ConfigurationExtensionPurpose.
            ext_dir = dst / "extension-adopted"
            ext_doc = json.loads(
                (ext_dir / "pair.json").read_text(encoding="utf-8"))
            self.assertEqual(ext_doc["kind"], "Configuration")
            self.assertGreaterEqual(len(ext_doc["adopted_objects"]), 5)
            self.assertEqual(
                ext_doc["identity"],
                {"uuid": "shared", "name": "shared", "child_uuids": "shared"})
            self.assertTrue((ext_dir / "base" / "Configuration.xml").is_file())
            left_cfg = ext_dir / "left" / "Configuration.xml"
            right_cfg = ext_dir / "right" / "Configuration.xml"
            self.assertEqual(_extract_uuid(left_cfg), _extract_uuid(right_cfg))
            self.assertIn("Customization", left_cfg.read_text(encoding="utf-8-sig"))
            self.assertIn("AddOn", right_cfg.read_text(encoding="utf-8-sig"))
            left_files = {
                p.relative_to(ext_dir / "left"): p.read_bytes()
                for p in (ext_dir / "left").rglob("*") if p.is_file()
            }
            right_files = {
                p.relative_to(ext_dir / "right"): p.read_bytes()
                for p in (ext_dir / "right").rglob("*") if p.is_file()
            }
            self.assertEqual(set(left_files), set(right_files))
            for rel, data in left_files.items():
                if rel.as_posix() == "Configuration.xml":
                    self.assertNotEqual(data, right_files[rel])
                else:
                    self.assertEqual(data, right_files[rel], rel)

    def test_collision_information_register_distinct_types_and_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "col_ir"
            doc = structural.build(
                "InformationRegister", "collision", dst, xml_version="2.20")
            name = doc["object"]["name"]
            left_root = _xml_elem(
                dst / "left" / "InformationRegisters" / ("%s.xml" % name))
            right_root = _xml_elem(
                dst / "right" / "InformationRegisters" / ("%s.xml" % name))

            def extract(root: ET.Element):
                obj = next(el for el in root if _local(el.tag) == "InformationRegister")
                props = next(el for el in obj if _local(el.tag) == "Properties")
                syn = [el.text for el in props.iter() if _local(el.tag) == "content"]
                obj_name = next(el.text for el in props if _local(el.tag) == "Name")
                type_ids = {el.text for el in obj.iter() if _local(el.tag) == "TypeId"}
                val_ids = {el.text for el in obj.iter() if _local(el.tag) == "ValueId"}
                resources = {
                    next(c.text for c in el.iter() if _local(c.tag) == "Name"): el.attrib["uuid"]
                    for el in obj.iter() if _local(el.tag) == "Resource"
                }
                return obj.attrib["uuid"], obj_name, syn, type_ids, val_ids, resources

            lu, ln, ls, lt, lv, lr = extract(left_root)
            ru, rn, rs, rt, rv, rr = extract(right_root)
            self.assertEqual(ln, rn)
            self.assertEqual(ls, rs)
            self.assertNotEqual(lu, ru)
            self.assertTrue(lt and lv)
            self.assertTrue(lt.isdisjoint(rt))
            self.assertTrue(lv.isdisjoint(rv))
            self.assertIn("Resource1", lr)
            self.assertEqual(set(lr), set(rr))
            self.assertNotEqual(lr["Resource1"], rr["Resource1"])

    def test_verify_pair_honors_compare_mapping_from_pair_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            for declared, explicit, expected in (
                ("ByObjectName", None, "ByObjectName"),
                (None, None, "ByObjectIDs"),
                ("ByObjectName", "ByObjectIDs", "ByObjectIDs"),
            ):
                pair_dir = Path(tmp) / ("p_%s_%s" % (declared, explicit))
                pair_dir.mkdir()
                doc = {
                    "case": "structural/collision",
                    "object": {"name": "Catalog_X"},
                    "delta": [],
                }
                if declared is not None:
                    doc["compare_mapping"] = declared
                (pair_dir / "pair.json").write_text(
                    json.dumps(doc), encoding="utf-8")
                seen = {}

                def fake_sides(_ib, _des, _l, _r, _w, *, mapping, **_kw):
                    seen["mapping"] = mapping
                    return {"objects": []}

                kwargs = {"platform_version": "8.3.27.2214", "xml_version": "2.20"}
                if explicit is not None:
                    kwargs["mapping"] = explicit
                with mock.patch.object(pair_verify, "_sides_with_retry", side_effect=fake_sides), \
                     mock.patch.object(pair_verify, "check_report", return_value={}), \
                     mock.patch.object(pair_verify, "_save_pair_artifacts",
                                       return_value=({}, {}, {}, True)):
                    res = pair_verify.verify(
                        Path("ibcmd"), Path("1cv8"), pair_dir,
                        Path(tmp) / ("w_%s_%s" % (declared, explicit)), **kwargs)
                self.assertEqual(seen["mapping"], expected)
                self.assertEqual(res["evidence"]["mapping"], expected)

    def test_cli_pair_structural_verify_dispatches_extension_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "struct_verify"
            merged_calls, ext_calls = [], []

            def fake_merge(_ib, _des, left, _right, _work, **_kw):
                merged_calls.append(Path(left).parent.name)
                return {"schema_version": 1, "invariant": "I10",
                        "status": "platform_proven"}

            def fake_ext(_ib, base, _left, _right, _work, **kw):
                ext_calls.append((Path(base).parent.name, kw["ext_name"]))
                return {"schema_version": 1, "invariant": "CFE",
                        "status": "platform_proven"}

            with mock.patch("xgen.commands.verify_set._executables",
                            return_value=(Path("ibcmd"), Path("1cv8"))), \
                 mock.patch.object(merge, "verify_merge", side_effect=fake_merge), \
                 mock.patch.object(merge, "verify_extension_pair", side_effect=fake_ext):
                rc = cli.main([
                    "gen", "pair-structural", "--kind", "Catalog",
                    "--case", "all", "--verify", "--xml-version", "2.20",
                    "--dst", str(dst), "--work", str(Path(tmp) / "work"),
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(len(ext_calls), 1)
            self.assertEqual(ext_calls[0][0], "extension-adopted")
            self.assertNotIn("extension-adopted", merged_calls)
            self.assertEqual(len(merged_calls), 5)


if __name__ == "__main__":
    unittest.main()
