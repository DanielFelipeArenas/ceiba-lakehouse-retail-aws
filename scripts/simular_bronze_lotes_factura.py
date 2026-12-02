"""Create a Bronze-like invoice set from the actual CSV and JSONL course lots."""

import argparse
import logging
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


logger = logging.getLogger(__name__)


INVOICE_COLUMNS = [
    "cod_tienda",
    "prefijo",
    "numero",
    "cufe",
    "fecha_hora",
    "num_caja",
    "cod_canal",
    "cliente_tipo_doc",
    "cliente_num_doc",
    "subtotal",
    "descuento",
    "iva",
    "total",
    "estado",
    "updated_at",
]


def controls(df, lot: str):
    columns = list(df.columns)
    hash_parts = [F.coalesce(F.col(c).cast("string"), F.lit("<NULL>")) for c in columns]
    return (
        df.withColumn("_origen", F.lit("drive"))
        .withColumn("_fuente", F.lit("factura"))
        .withColumn("_lote", F.lit(lot))
        .withColumn("_fecha_ingesta", F.current_timestamp())
        .withColumn("_hash_registro", F.sha2(F.concat_ws("||", *hash_parts), 256))
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lote-01", required=True, help="Carpeta de lote_01")
    parser.add_argument("--lote-02", required=True, help="Carpeta de lote_02")
    parser.add_argument("--output", default="data/bronze_lotes_factura")
    args = parser.parse_args()

    spark = SparkSession.builder.appName("ceiba-bronze-lotes-factura").getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")

    lote01 = (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .option("encoding", "UTF-8")
        .csv(str(Path(args.lote_01) / "facturas.csv"))
    )
    lote01 = lote01.select(*INVOICE_COLUMNS)

    raw02 = (
        spark.read.option("primitivesAsString", True)
        .json(str(Path(args.lote_02) / "ventas.jsonl"))
    )
    lote02 = raw02.select(
        F.col("codTienda").cast("string").alias("cod_tienda"),
        F.col("prefijo").cast("string").alias("prefijo"),
        F.col("numero").cast("string").alias("numero"),
        F.col("cufe").cast("string").alias("cufe"),
        F.col("fechaHora").cast("string").alias("fecha_hora"),
        F.col("numCaja").cast("string").alias("num_caja"),
        F.col("codCanal").cast("string").alias("cod_canal"),
        F.col("clienteTipoDoc").cast("string").alias("cliente_tipo_doc"),
        F.col("clienteNumDoc").cast("string").alias("cliente_num_doc"),
        F.col("subtotal").cast("string").alias("subtotal"),
        F.col("descuento").cast("string").alias("descuento"),
        F.col("iva").cast("string").alias("iva"),
        F.col("total").cast("string").alias("total"),
        F.col("estado").cast("string").alias("estado"),
        F.col("updatedAt").cast("string").alias("updated_at"),
    )

    lot1_controlled = controls(lote01, "lote_01")
    lot2_controlled = controls(lote02, "lote_02")
    combined = lot1_controlled.unionByName(lot2_controlled)
    (
        combined.write.mode("overwrite")
        .partitionBy("_fuente", "_lote")
        .parquet(args.output)
    )
    logger.info(f"Bronze de facturas de lotes 1 y 2 escrito en {args.output}")
    spark.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
