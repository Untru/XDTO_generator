"""Наборы значений: перечисления, списки, поля, типы, картинки."""

import unittest

from xgen import values
from xgen.cases import variants
from xgen.model.xdto import Property


def prop(name, type_name, is_list=False):
    return Property(name, type_name, "d4p1", is_list, False, None,
                    -1 if is_list else 1)


def context(kind="Catalog", name="Catalog_1", **kwargs):
    return values.Context(objects=[{"kind": kind, "name": name}], kind=kind,
                          ref_pool={"Catalog": ["Catalog.A", "Catalog.B"],
                                    "Document": ["Document.D"],
                                    "CommonPicture": ["CommonPicture.P"],
                                    "Enum": ["Enum.E"]},
                          ref_targets={"BasedOn": ["Catalog"],
                                       "DefaultObjectForm": ["CommonForm"]},
                          field_names=["Description", "Code"],
                          **kwargs)


class Model:
    def enum_values(self, name):
        return []


class Sets(unittest.TestCase):
    def domain(self, name, type_name, is_list=False):
        return values.domains(Model(), prop(name, type_name, is_list),
                              context())

    def test_type_description_has_manager_types(self):
        domain = values.domains(
            Model(), prop("Type", "TypeDescription"),
            values.Context(objects=[], kind="DefinedType",
                           ref_pool={"Catalog": ["Catalog.A"],
                                     "Constant": ["Constant.C"],
                                     "WSReference": ["WSReference.W"]}))
        inners = "".join(item["inner"] for item in domain)
        for suffix in ("CatalogObject", "WSReferenceManager"):
            self.assertIn("cfg:%s." % suffix, inners)
        # Платформа отвергает эти типы в DefinedType (проверено DESIGNER).
        for suffix in ("CatalogSelection", "CatalogList", "ConstantManager"):
            self.assertNotIn("cfg:%s." % suffix, inners)

    def test_type_description_keeps_selection_outside_defined_type(self):
        domain = values.domains(
            Model(), prop("Type", "TypeDescription"),
            values.Context(objects=[], kind="Catalog",
                           ref_pool={"Catalog": ["Catalog.A"],
                                     "Constant": ["Constant.C"]}))
        inners = "".join(item["inner"] for item in domain)
        for suffix in ("CatalogSelection", "CatalogList", "ConstantManager"):
            self.assertIn("cfg:%s." % suffix, inners)

    def test_reference_list_has_compositions(self):
        domain = self.domain("BasedOn", "MDListType", True)
        inners = [item["inner"] for item in domain]
        self.assertTrue(any(inner.count("<xr:Item") > 1 for inner in inners))
        self.assertTrue(any(inner.count("<xr:Item") == 2 for inner in inners))

    def test_fields_are_combined(self):
        domain = self.domain("InputByString", "FieldList")
        inners = [item["inner"] for item in domain]
        self.assertTrue(any(inner.count("<xr:Field>") >= 2 for inner in inners))

    def test_type_description_has_primitives_and_refs(self):
        domain = self.domain("Type", "TypeDescription")
        inner = "".join(item["inner"] for item in domain)
        for needle in ("xs:boolean", "xs:dateTime", "cfg:CatalogRef.A",
                       "cfg:CatalogObject.A", "cfg:CatalogSelection.A",
                       "cfg:CatalogList.A", "cfg:DocumentRef.D"):
            self.assertIn(needle, inner)

    def test_picture_names_from_data(self):
        self.assertIn("StdPicture.Refresh", values.picture_names())
        domain = self.domain("Picture", "Picture")
        self.assertGreaterEqual(len(domain), 5)

    def test_choice_parameters_forms(self):
        domain = self.domain("ChoiceParameters", "ChoiceParameters")
        inner = "".join(item["inner"] for item in domain)
        self.assertIn("DesignTimeRef", inner)
        self.assertIn('xsi:type="xs:string"', inner)

    def test_fill_value_design_time_ref(self):
        domain = self.domain("FillValue", "")
        self.assertTrue(any(item["attrs"].get("xsi:type") == "xr:DesignTimeRef"
                            for item in domain))

    def test_list_types_get_more_states(self):
        rules = {"maxValuesPerProperty": 6, "maxValuesByList": 10}
        self.assertEqual(
            variants.limit_for("Catalog", prop("BasedOn", "MDListType", True),
                               rules), 10)
        self.assertEqual(
            variants.limit_for("Catalog", prop("Hierarchical", "boolean"),
                               rules), 6)


if __name__ == "__main__":
    unittest.main()
