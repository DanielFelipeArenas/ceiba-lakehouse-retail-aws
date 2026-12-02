"""Contract tests: no credentials, Spark, or AWS needed."""
import ast
import copy
import json
import unittest
from pathlib import Path

from glue.to_bronze import (
    CONTROL,
    LEGACY,
    normalized_names,
    overlaps,
    parse_s3_uri,
    relative_path,
    require_columns,
    select_tables,
    source_uri,
    validate_args,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config/ingestion_sources.json").read_text(encoding="utf-8"))
ARGS = {
    "bucket": "test-bucket", "database": "bronze_v2", "batch_id": "base_inicial",
    "landing_prefix": "landing/base_inicial/neon/", "bronze_prefix": "bronze/v2/",
    "config_uri": "s3://test-bucket/config/ingestion_sources.json", "aws_region": "us-east-2",
    "modo": "validar", "read_mode": "landing",
}


class TestBronzeContract(unittest.TestCase):
    def test_config_version_and_total(self):
        self.assertEqual(CONFIG["version"], 2)
        total = sum(entry["expected_count"] for batch in CONFIG["batches"].values()
                    for entry in batch["tables"].values())
        self.assertEqual(total, 4344238)

    def test_modes_all_batches(self):
        for batch_id, size in [
            ("base_inicial", 14),
            ("lote_01", 4),
            ("lote_02", 4),
            ("catalogos", 3),
        ]:
            for mode in ("validar", "completo"):
                _, names = select_tables(CONFIG, batch_id, mode, "landing")
                self.assertEqual(len(names), size)
        _, names = select_tables(CONFIG, "base_inicial", "prueba", "landing")
        self.assertEqual(names, ["tienda", "cliente"])

    def test_legacy_only_monthly(self):
        for batch_id in ("lote_01", "lote_02"):
            self.assertEqual(len(select_tables(CONFIG, batch_id, "completo", "legacy")[1]), 4)
        with self.assertRaises(ValueError):
            select_tables(CONFIG, "base_inicial", "completo", "legacy")

    def test_paths_and_overlap(self):
        self.assertEqual(relative_path("/bronze/v2/"), "bronze/v2")
        self.assertEqual(parse_s3_uri(ARGS["config_uri"]), ("test-bucket", "config/ingestion_sources.json"))
        for path in ("", "landing/../bronze", "landing//x", "s3://bucket/x"):
            with self.assertRaises(ValueError):
                relative_path(path)
        self.assertTrue(overlaps("s3://test-bucket/bronze/cliente/", "s3://test-bucket/bronze/cliente/v2/"))
        self.assertFalse(overlaps("s3://test-bucket/bronze/cliente/", "s3://test-bucket/bronze/v2/cliente/"))

    def test_args(self):
        validate_args(ARGS)
        for key, value in [("modo", "bad"), ("database", "db;DROP"), ("read_mode", "bad"),
                           ("bronze_prefix", "landing/v2/"), ("bronze_prefix", "bronze/")]:
            with self.assertRaises(ValueError):
                validate_args({**ARGS, key: value})
        validate_args({**ARGS, "read_mode": "legacy", "legacy_database": "bronze"})
        with self.assertRaises(ValueError):
            validate_args({**ARGS, "read_mode": "legacy", "legacy_database": ARGS["database"]})

    def test_source_uri(self):
        self.assertEqual(source_uri(ARGS, {"path": "tienda/"}), "s3://test-bucket/landing/base_inicial/neon/tienda/")
        self.assertEqual(source_uri({**ARGS, "landing_prefix": "landing/lotes/lote_2/"}, {"path": "ventas.jsonl"}),
                         "s3://test-bucket/landing/lotes/lote_2/ventas.jsonl")

    def test_json_names_and_collision(self):
        self.assertEqual(normalized_names(["codTienda", "clienteNumDoc", "updatedAt"]),
                         ["cod_tienda", "cliente_num_doc", "updated_at"])
        self.assertEqual(normalized_names(["StoreCode"], {"store_code": "cod_tienda"}), ["cod_tienda"])
        with self.assertRaises(ValueError):
            normalized_names(["codTienda", "cod_tienda"])

    def test_strict_schema(self):
        require_columns(["numero", "cod_tienda"], ["cod_tienda", "numero"], "factura")
        for columns in (["numero"], ["cod_tienda", "numero", "otro"], ["numero", "numero", "cod_tienda"]):
            with self.assertRaises(RuntimeError):
                require_columns(columns, ["cod_tienda", "numero"], "factura")

    def test_hash_types_preserve_codes(self):
        cliente = CONFIG["tables"]["cliente"]["hash_types"]
        self.assertNotIn("numero_documento", cliente)
        self.assertNotIn("cod_municipio_dane", cliente)
        self.assertEqual(cliente["updated_at"], "timestamp")
        self.assertEqual(CONFIG["tables"]["factura"]["hash_types"]["total"], "number")
        bad = copy.deepcopy(CONFIG)
        bad["tables"]["cliente"]["hash_types"]["invalid_column"] = "number"
        with self.assertRaises(ValueError):
            select_tables(bad, "base_inicial", "prueba", "landing")

    def test_metadata_contract(self):
        self.assertEqual(CONTROL, ["_origen", "_fuente", "_lote", "_fecha_ingesta", "_hash_registro"])
        self.assertEqual(len(set(CONTROL + LEGACY)), 8)

    def test_no_print_or_destructive_writes(self):
        for path in (ROOT / "glue").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            funcs = [n.func for n in ast.walk(tree) if isinstance(n, ast.Call)]
            self.assertFalse(any(isinstance(f, ast.Name) and f.id == "print" for f in funcs), path.name)
            methods = {f.attr for f in funcs if isinstance(f, ast.Attribute)}
            self.assertTrue({"get_logger", "info", "error"} <= methods, path.name)
            self.assertFalse({"overwrite", "overwritePartitions", "createOrReplace", "delete_objects", "dropTable"} & methods, path.name)


if __name__ == "__main__":
    unittest.main()
