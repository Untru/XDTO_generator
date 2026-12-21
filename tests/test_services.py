"""Вложенные сервисные цепочки: все слоты и все значения HTTPMethod."""

import unittest

from xgen import values
from xgen.cases import nested, variants
from xgen.model import platform, xdto

HTTP_METHODS = {
    "GET", "HEAD", "PUT", "POST", "DELETE", "PATCH", "MERGE", "OPTIONS",
    "TRACE", "CONNECT", "PROPFIND", "PROPPATCH", "MOVE", "COPY", "LOCK",
    "UNLOCK", "MKCOL", "Any",
}


class ServiceChains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = xdto.XDToModel.from_platform_bin(platform.find("8.3.27.2214"))
        cls.rules = variants.load_rules()

    def specs(self, kind):
        return nested.nested_chain_specs(self.model, kind, self.rules)

    def test_all_http_methods(self):
        cases = [item for item in self.specs("HTTPService")
                 if item["property"].endswith(".HTTPMethod")]
        found = {values.describe(item["value"]) for item in cases}
        self.assertEqual(found, HTTP_METHODS)
        self.assertEqual(len(cases), len(HTTP_METHODS))

    def test_all_service_slots(self):
        http = {item["property"] for item in self.specs("HTTPService")}
        web = {item["property"] for item in self.specs("WebService")}
        self.assertEqual(http, {
            "URLTemplate.Template",
            "URLTemplate.Method.HTTPMethod",
            "URLTemplate.Method.Handler",
        })
        self.assertEqual(web, {
            "Operation.XDTOReturningValueType",
            "Operation.Nillable",
            "Operation.Transactioned",
            "Operation.ProcedureName",
            "Operation.DataLockControlMode",
            "Operation.Parameter.XDTOValueType",
            "Operation.Parameter.Nillable",
            "Operation.Parameter.TransferDirection",
        })

    def test_render_keeps_override(self):
        cases = self.specs("WebService")
        case = next(item for item in cases
                    if item["property"] == "Operation.ProcedureName"
                    and values.describe(item["value"]))
        text = nested.nested_chain_render("WebService", "WebService_1", case,
                                          self.rules)
        self.assertIn("<ProcedureName>ProcedureName</ProcedureName>", text)
        self.assertIn("<Operation ", text)
        self.assertIn("<Parameter ", text)


if __name__ == "__main__":
    unittest.main()
