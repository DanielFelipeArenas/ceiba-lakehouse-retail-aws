import csv
import io
import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError
from converter import CATALOGOS, convert_xlsx, dane_code
from handler import lambda_handler
from openpyxl import Workbook


def workbook_bytes(name, *, bad_header=False, duplicate=False, missing=False):
    config = CATALOGOS[name]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = config["sheet"]
    for _ in range(config["header"] - 1):
        sheet.append(["Título"])
    headers = config["columns"].copy()
    if bad_header:
        headers[0] = "incorrecto"
    sheet.append(headers)
    for i in range(config["expected"] - int(missing)):
        n = 0 if duplicate and i == 1 else i
        if name == "divipola_geografia.xlsx":
            row = [5, "Antioquia", 5001 + n, f"Municipio {n}", "Andina", 6.2, -75.5]
        elif name == "festivos_colombia.xlsx":
            row = [datetime(2025, 1, 1) + timedelta(days=i), "Festivo", "Nacional"]
        else:
            row = [f"T{n:04d}", "Tienda", 100, None] + [0] * 22
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    workbook.close()
    return out.getvalue()


def csv_rows(content):
    return list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))


class ConverterTests(unittest.TestCase):
    def test_divipola(self):
        name = "divipola_geografia.xlsx"
        content, summary = convert_xlsx(name, workbook_bytes(name))
        rows = csv_rows(content)
        self.assertEqual(summary, {"records": 62, "columns": 7})
        self.assertEqual(rows[0], CATALOGOS[name]["columns"])
        self.assertEqual((rows[1][0], rows[1][2]), ("05", "05001"))

    def test_festivos(self):
        name = "festivos_colombia.xlsx"
        content, summary = convert_xlsx(name, workbook_bytes(name))
        self.assertEqual(summary["records"], 72)
        self.assertEqual(csv_rows(content)[1][0], "2025-01-01")

    def test_metas(self):
        name = "metas_venta.xlsx"
        content, summary = convert_xlsx(name, workbook_bytes(name))
        self.assertEqual(summary, {"records": 151, "columns": 26})
        self.assertEqual(csv_rows(content)[1][3], "")

    def test_bad_header(self):
        name = "divipola_geografia.xlsx"
        with self.assertRaisesRegex(ValueError, "Encabezado"):
            convert_xlsx(name, workbook_bytes(name, bad_header=True))

    def test_bad_count(self):
        name = "festivos_colombia.xlsx"
        with self.assertRaisesRegex(ValueError, "Conteo"):
            convert_xlsx(name, workbook_bytes(name, missing=True))

    def test_duplicate_municipality(self):
        name = "divipola_geografia.xlsx"
        with self.assertRaisesRegex(ValueError, "repetidos"):
            convert_xlsx(name, workbook_bytes(name, duplicate=True))

    def test_duplicate_store(self):
        name = "metas_venta.xlsx"
        with self.assertRaisesRegex(ValueError, "repetido"):
            convert_xlsx(name, workbook_bytes(name, duplicate=True))

    def test_invalid_dane(self):
        for value in (None, "ABCDE", "123456", "12.5"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                dane_code(value, 5)


class HandlerTests(unittest.TestCase):
    name = "divipola_geografia.xlsx"

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "CATALOG_BUCKET": "test-bucket",
            "CATALOG_SOURCE_PREFIX": "landing/catalogos",
            "CATALOG_DESTINATION_PREFIX": "landing/catalogos/csv",
            "CATALOG_DESTINATION_LAYOUT": "flat",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client_patch = patch("handler.boto3.client")
        self.client = self.client_patch.start()
        self.addCleanup(self.client_patch.stop)
        self.s3 = Mock()
        self.client.return_value = self.s3
        self.source = workbook_bytes(self.name)
        self.content, _ = convert_xlsx(self.name, self.source)
        self.s3.get_object.side_effect = lambda **kwargs: self.response(self.source)

    @staticmethod
    def response(data):
        return {"Body": io.BytesIO(data), "ContentLength": len(data)}

    def test_dry_run_default(self):
        result = lambda_handler({"catalog": self.name}, None)
        self.assertEqual(result["status"], "validated")
        self.assertEqual(result["records"], 62)
        self.s3.put_object.assert_not_called()

    def test_publish(self):
        result = lambda_handler({"catalog": self.name, "dry_run": False}, None)
        self.assertEqual(result["status"], "created")
        args = self.s3.put_object.call_args.kwargs
        self.assertEqual(args["Key"], "landing/catalogos/csv/divipola_geografia.csv")
        self.assertEqual(args["IfNoneMatch"], "*")
        self.assertEqual(args["Body"], self.content)

    def test_by_schema(self):
        with patch.dict(os.environ, {"CATALOG_DESTINATION_LAYOUT": "by_schema"}):
            result = lambda_handler({"catalog": self.name}, None)
        self.assertTrue(result["destination"].endswith("divipola_geografia/divipola_geografia.csv"))

    def test_existing_identical(self):
        self.s3.put_object.side_effect = ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.s3.get_object.side_effect = [self.response(self.source), self.response(self.content)]
        result = lambda_handler({"catalog": self.name, "dry_run": False}, None)
        self.assertEqual(result["status"], "unchanged")

    def test_existing_different(self):
        self.s3.put_object.side_effect = ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.s3.get_object.side_effect = [self.response(self.source), self.response(b"different")]
        with self.assertRaisesRegex(ValueError, "no se sobrescribe"):
            lambda_handler({"catalog": self.name, "dry_run": False}, None)

    def test_invalid_event(self):
        for event in ({"catalog": "unknown.xlsx"}, {"catalog": self.name, "dry_run": "false"},
                      {"catalog": self.name, "destination": "anywhere"}):
            with self.subTest(event=event), self.assertRaises(ValueError):
                lambda_handler(event, None)
        self.client.assert_not_called()

    def test_invalid_source_not_published(self):
        self.s3.get_object.side_effect = [self.response(workbook_bytes(self.name, bad_header=True))]
        with self.assertRaises(ValueError):
            lambda_handler({"catalog": self.name, "dry_run": False}, None)
        self.s3.put_object.assert_not_called()


if __name__ == "__main__":
    unittest.main()
