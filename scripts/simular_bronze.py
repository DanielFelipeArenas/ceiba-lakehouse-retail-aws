"""Build a small, local Bronze-like Parquet set from exported OLTP CSV files."""

import argparse
import logging
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


logger = logging.getLogger(__name__)


TABLE_NAMES = {
    "factura": "factura",
    "facturas": "factura",
    "detalle_factura": "detalle_factura",
    "pagos_factura": "pago_factura",
    "pago_factura": "pago_factura",
    "clientes": "cliente",
    "cliente": "cliente",
    "tienda": "tienda",
    "horario_tienda": "horario_tienda",
    "caja": "caja",
    "zona_comercial": "zona_comercial",
    "producto": "producto",
    "precio_producto": "precio_producto",
    "categoria": "categoria",
    "marca": "marca",
    "canal_venta": "canal_venta",
    "medio_pago": "medio_pago",
}
CONTROL_COLUMNS = {
    "_origen",
    "_fuente",
    "_lote",
    "_fecha_ingesta",
    "_hash_registro",
}


def table_for(path: Path) -> str:
    table = TABLE_NAMES.get(path.stem.lower())
    if table is None:
        raise ValueError(
            f"No hay mapeo para {path.name}; use un CSV de una tabla fuente "
            "con nombre conocido (facturas, detalle_factura, pagos_factura, clientes)."
        )
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Carpeta con CSV exportados")
    parser.add_argument("--output", default="data/bronze_sim")
    parser.add_argument("--lote", default="base_local", help="Etiqueta local de lote")
    args = parser.parse_args()

    input_dir = Path(args.input)
    files = sorted(input_dir.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No hay archivos CSV en {input_dir}")

    spark = SparkSession.builder.appName("ceiba-simular-bronze").getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    dataframes = []
    for path in files:
        table = table_for(path)
        df = (
            spark.read.option("header", True)
            .option("inferSchema", False)
            .option("encoding", "UTF-8")
            .csv(str(path))
        )
        business_columns = [c for c in df.columns if c not in CONTROL_COLUMNS]
        if not business_columns:
            raise ValueError(f"{path.name} no tiene columnas de negocio")

        hash_parts = [
            F.coalesce(F.col(c).cast("string"), F.lit("<NULL>"))
            for c in business_columns
        ]
        df = (
            df.withColumn("_origen", F.lit("neon"))
            .withColumn("_fuente", F.lit(table))
            .withColumn("_lote", F.lit(args.lote))
            .withColumn("_fecha_ingesta", F.current_timestamp())
            .withColumn("_hash_registro", F.sha2(F.concat_ws("||", *hash_parts), 256))
        )
        dataframes.append(df)
        logger.info(f"Bronze simulado: {path.name} -> _fuente={table}")

    combined = dataframes[0]
    for df in dataframes[1:]:
        combined = combined.unionByName(df, allowMissingColumns=True)

    (
        combined.write.mode("overwrite")
        .partitionBy("_fuente", "_lote")
        .parquet(args.output)
    )
    logger.info(f"Bronze simulado escrito en {args.output}")
    spark.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
