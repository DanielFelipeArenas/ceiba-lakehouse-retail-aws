"""Unit tests without network, AWS credentials, or Glue dependencies."""
import ast
import json
import unittest
from pathlib import Path

from glue.extract_neon import (
    identifier,
    landing_prefix,
    parse_s3_uri,
    select_tables,
    source_sql,
)

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config/ingestion_sources.json").read_text())


class TestIngestion(unittest.TestCase):
    def test_historical_counts(self):
        batch = CONFIG["batches"]["base_inicial"]
        self.assertEqual(len(batch["tables"]), 14)
        self.assertEqual(sum(t["expected_count"] for t in batch["tables"].values()), 3872362)

    def test_monthly_counts(self):
        for name, expected in [("lote_01", 236279), ("lote_02", 235312)]:
            self.assertEqual(sum(t["expected_count"] for t in CONFIG["batches"][name]["tables"].values()), expected)

    def test_all_tables_have_schema(self):
        for batch in CONFIG["batches"].values():
            for name in batch["tables"]:
                cols = CONFIG["tables"][name]["columns"]
                self.assertTrue(cols)
                self.assertEqual(len(cols), len(set(cols)))
                self.assertTrue(all(identifier(col) == col for col in cols))

    def test_modes(self):
        batch = CONFIG["batches"]["base_inicial"]
        self.assertEqual(select_tables(batch, "prueba"), ["tienda"])
        self.assertEqual(len(select_tables(batch, "validar")), 14)
        self.assertEqual(len(select_tables(batch, "completo")), 14)
        with self.assertRaises(ValueError):
            select_tables(batch, "incorrecto")
        with self.assertRaises(ValueError):
            select_tables(CONFIG["batches"]["lote_01"], "completo")

    def test_paths(self):
        self.assertEqual(landing_prefix("/landing/base_inicial/neon/"), "landing/base_inicial/neon/")
        self.assertEqual(parse_s3_uri("s3://example/config/ingestion_sources.json"), ("example", "config/ingestion_sources.json"))
        for path in ("bronze/", "landing/../bronze", "landing//test"):
            with self.assertRaises(ValueError):
                landing_prefix(path)
        with self.assertRaises(ValueError):
            parse_s3_uri("https://example/file.json")

    def test_production_logging(self):
        path = Path(__file__).resolve().parents[1] / "glue/extract_neon.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
        self.assertFalse(any(
            isinstance(func, ast.Name) and func.id == "print"
            for func in calls
        ))
        logger_methods = {
            func.attr for func in calls if isinstance(func, ast.Attribute)
        }
        self.assertTrue({"get_logger", "info", "error"} <= logger_methods)

    def test_sql(self):
        query = source_sql("retail", "horario_tienda", CONFIG["tables"]["horario_tienda"]["columns"])
        self.assertIn("hora_apertura::text AS hora_apertura", query)
        self.assertIn("hora_cierre::text AS hora_cierre", query)
        with self.assertRaises(ValueError):
            source_sql("retail;DROP", "tienda", ["cod_tienda"])


if __name__ == "__main__":
    unittest.main()
