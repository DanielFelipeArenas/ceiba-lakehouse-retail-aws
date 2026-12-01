"""Optional integration tests with local PySpark 3.5 / Glue Docker.

Synthetic records only. Does not connect to AWS or create Iceberg tables.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from glue.to_bronze import add_control, align_business, read_landing

HAS_SPARK = importlib.util.find_spec("pyspark") is not None


@unittest.skipUnless(HAS_SPARK, "PySpark no instalado; ejecutar en imagen Docker de Glue")
class TestBronzeSpark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pyspark.sql import SparkSession
        cls.spark = (SparkSession.builder.master("local[2]").appName("ceiba-bronze-tests")
                     .config("spark.sql.session.timeZone", "UTC")
                     .config("spark.ui.enabled", "false")
                     .config("spark.sql.shuffle.partitions", "2").getOrCreate())
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_json_arrays_inherit_keys(self):
        record = {"codTienda": "T001", "prefijo": "A", "numero": 10,
                  "detalle": [{"linea": 1, "sku": "0001"}, {"linea": 2, "sku": "0002"}],
                  "pagos": [{"secuencia": 1, "valor": 12.5}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ventas.jsonl"
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            entry = {"array": "detalle", "parent_keys": ["cod_tienda", "prefijo", "numero"]}
            df = read_landing(self.spark, path.as_uri(), "jsonl", entry)
            df = align_business(df, ["cod_tienda", "prefijo", "numero", "linea", "sku"], "detalle")
            self.assertEqual(df.count(), 2)
            self.assertEqual({r.sku for r in df.collect()}, {"0001", "0002"})
            self.assertEqual({r.numero for r in df.collect()}, {"10"})

    def test_hash_normalization_and_code_integrity(self):
        from pyspark.sql import functions as F
        cols = ["codigo", "valor", "fecha", "activo", "nota"]
        types = {"valor": "number", "fecha": "timestamp", "activo": "boolean"}
        data = [("05001", "010.00", "2026-08-01T05:00:00Z", "t", None),
                ("05001", "10.0", "2026-08-01T00:00:00-05:00", "true", None),
                ("05001", "10", "2026-08-01 00:00:00", "1", None),
                ("5001", "10", "2026-08-01T05:00:00Z", "true", None),
                ("05001", "10", "2026-08-01T05:00:00Z", "true", "")]
        df = self.spark.createDataFrame(data, "codigo string, valor string, fecha string, activo string, nota string")
        df = (df.withColumn("_batch_id", F.lit("test")).withColumn("_ingested_at", F.current_timestamp())
              .withColumn("_source_file", F.lit("s3://test/landing/test")))
        result = add_control(df, {"columns": cols, "hash_types": types},
                             {"source_timezone": "America/Bogota", "source": "lotes"}).collect()
        hashes = {r.valor: r._hash_registro for r in result if r.codigo == "05001" and r.nota is None}
        self.assertEqual(len(set(hashes.values())), 1)
        self.assertEqual(len({r._hash_registro for r in result}), 3)
        self.assertIn("010.00", {r.valor for r in result})
