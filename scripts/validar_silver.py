"""Validate local Silver outputs without printing personal data."""

import argparse
import logging

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


logger = logging.getLogger(__name__)


EXPECTED = {
    "factura": 35_260,
    "detalle_factura": 129_540,
    "pago_factura": 36_552,
    "cliente": 15_105,
}
PII_COLUMNS = {
    "numero_documento",
    "numero_documento_normalizado",
    "cliente_num_doc",
    "nombres",
    "apellidos",
    "razon_social",
    "email",
    "celular",
    "fecha_nacimiento",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="data/silver_local_2026_01")
    args = parser.parse_args()

    spark = SparkSession.builder.appName("validar-silver-v0").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    failures = []
    rows = []
    for table, expected in EXPECTED.items():
        df = spark.read.parquet(f"{args.root}/{table}")
        count = df.count()
        rows.append((table, count, expected))
        if count != expected:
            failures.append(f"{table}: se esperaban {expected}, hay {count}")
        leaked = sorted(PII_COLUMNS.intersection(df.columns))
        if leaked:
            failures.append(f"{table}: columnas personales en claro: {', '.join(leaked)}")

    invoice = spark.read.parquet(f"{args.root}/factura")
    duplicate_ids = (
        invoice.groupBy("factura_id")
        .count()
        .filter(F.col("count") > 1)
        .count()
    )
    if duplicate_ids:
        failures.append(f"factura_id repetidos: {duplicate_ids}")

    details = spark.read.parquet(f"{args.root}/detalle_factura")
    payments = spark.read.parquet(f"{args.root}/pago_factura")
    if details.filter(F.col("anio") != 2026).count():
        failures.append("detalle_factura contiene años distintos de 2026")
    if payments.filter(F.col("anio") != 2026).count():
        failures.append("pago_factura contiene años distintos de 2026")

    for table, count, expected in rows:
        logger.info(f"{table}: {count} (esperado {expected})")
    logger.info(f"factura_id duplicados: {duplicate_ids}")
    if failures:
        raise SystemExit("Validación fallida: " + "; ".join(failures))
    logger.info("Validación Silver correcta; no se imprimieron valores personales.")
    spark.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
