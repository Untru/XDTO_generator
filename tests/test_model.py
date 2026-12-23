"""XDTO-модель и чтение .res: разбор без платформы и прогон на платформе."""

import unittest

from xgen.model import platform, res, xdto

MD = "http://v8.1c.ru/8.3/MDClasses"

# Минимальная модель в форме, которую читает xdto._parse: корень `package`
# содержит вложенные пакеты, по одному на targetNamespace.
MODEL = b"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://v8.1c.ru/8.1/xdto">
  <package targetNamespace="http://v8.1c.ru/8.3/MDClasses">
    <objectType name="DocumentProperties">
      <property name="Name" type="xs:string"/>
      <property name="NumberLength" type="xs:decimal" lowerBound="1" upperBound="10"/>
      <property name="BasedOn" type="xr:MDListType" upperBound="-1"/>
    </objectType>
    <objectType name="DocumentChildObjects">
      <property name="Attribute"/>
      <property name="Form"/>
    </objectType>
    <valueType name="ChoiceMode"><enumeration>QuickChoice</enumeration></valueType>
  </package>
  <package targetNamespace="http://example.com/xr">
    <objectType name="MDListType"/>
  </package>
  <package targetNamespace="http://example.com/ext">
    <property name="StandaloneContent" type="xr:MDListType"/>
  </package>
</package>
"""


class ParseModel(unittest.TestCase):
    def setUp(self):
        self.model = xdto.XDToModel.from_documents([("model.xdto", MODEL)])

    def test_kind_and_property_types(self):
        properties = {prop.name: prop for prop in self.model.properties("Document")}
        self.assertEqual(set(properties), {"Name", "NumberLength", "BasedOn"})
        self.assertTrue(properties["Name"].is_primitive)
        self.assertEqual(properties["NumberLength"].lower, 1)
        self.assertEqual(properties["NumberLength"].upper, 10)
        self.assertFalse(properties["NumberLength"].is_list)
        self.assertTrue(properties["BasedOn"].is_list)

    def test_child_object_order(self):
        self.assertEqual(self.model.child_object_order("Document"),
                         ["Attribute", "Form"])

    def test_enum_values(self):
        self.assertEqual(self.model.enum_values("ChoiceMode"), ["QuickChoice"])

    def test_no_dangling_types(self):
        self.assertEqual(self.model.dangling_types(), [])

    def test_dangling_type_is_reported(self):
        broken = MODEL.replace(b'type="xr:MDListType"', b'type="xr:Unknown"')
        model = xdto.XDToModel.from_documents([("broken.xdto", broken)])
        self.assertEqual(model.dangling_types(), ["Unknown"])

    def test_foreign_namespace_is_not_a_kind(self):
        self.assertNotIn("MDListType", self.model.kinds)

    def test_package_property_is_available(self):
        self.assertTrue(self.model.has_package_property(
            "StandaloneContent", "http://example.com/ext"))
        self.assertFalse(self.model.has_package_property(
            "StandaloneContent", "http://example.com/xr"))
        self.assertIsNone(self.model.package_property("Absent"))

    def test_broken_xml_raises_model_error(self):
        with self.assertRaises(xdto.ModelError):
            xdto.XDToModel.from_documents([("bad.xdto", b"<package>")])


class ResFormat(unittest.TestCase):
    def test_small_file(self):
        with self.assertRaises(res.ResFormatError):
            res.ResBundle(b"\x00" * 8, "small")

    def test_wrong_magic(self):
        with self.assertRaises(res.ResFormatError):
            res.ResBundle(b"\x20\x00\x00\x00" + b"\x00" * 28, "magic")

    def test_optional_form_model_errors_keep_fallback(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from xgen import form_model

        class FakeBundle:
            def __init__(self, data, source):
                pass

            def find_binary(self, resource):
                return MODEL

        with tempfile.TemporaryDirectory() as directory:
            for name in xdto.PLATFORM_MODELS:
                Path(directory, name + ".res").write_bytes(b"x")
            with mock.patch.object(xdto, "ResBundle", FakeBundle), \
                    mock.patch.object(
                        form_model, "from_platform_bin",
                        side_effect=form_model.FormModelError("partial")):
                model = xdto.XDToModel.from_platform_bin(directory)
            self.assertIsNone(model.form_model)
            self.assertEqual(model.form_model_error, "partial")
            self.assertEqual(model.form_model_state, "incomplete")
            self.assertIn("Document", model.kinds)
            from xgen import versioning

            with versioning.use_model(model):
                with self.assertRaises(form_model.FormModelError):
                    form_model.require_complete()
            for error in (res.ResFormatError("bad res"),
                          NotImplementedError("pool")):
                with mock.patch.object(xdto, "ResBundle", FakeBundle), \
                        mock.patch.object(
                            form_model, "from_platform_bin",
                            side_effect=error):
                    model = xdto.XDToModel.from_platform_bin(directory)
                self.assertIsNone(model.form_model)
                self.assertEqual(model.form_model_error, str(error))
                self.assertEqual(model.form_model_state, "fallback")


@unittest.skipUnless(platform.candidates(), "платформа 1С не установлена")
class RealPlatform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary = platform.find()
        cls.model = xdto.XDToModel.from_platform_bin(cls.binary)

    def test_model_is_complete(self):
        self.assertGreaterEqual(len(self.model.kinds), 70)
        self.assertGreaterEqual(len(self.model.properties("Document")), 40)
        self.assertEqual(self.model.dangling_types(), [])

    def test_resource_bundle_has_model(self):
        data = res.read_resource(self.binary / "backend_root.res", "model.xdto")
        self.assertIsNotNone(data)
        payload = data.lstrip(b"\xef\xbb\xbf \r\n\t")
        self.assertTrue(payload.startswith(b"<"))

    def test_versions_are_sorted(self):
        versions = [path.parent.name for path in platform.candidates()]
        keys = [platform.version_key(name) for name in versions]
        self.assertEqual(keys, sorted(keys, reverse=True))


if __name__ == "__main__":
    unittest.main()
