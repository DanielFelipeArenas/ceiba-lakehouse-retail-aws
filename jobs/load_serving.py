"""Publica una instantánea Gold completa en PostgreSQL usando una transacción."""
import argparse
import logging
import json

import pyarrow.dataset as ds
from pyspark.sql import SparkSession


logger = logging.getLogger(__name__)

TABLES = (
    "dim_fecha", "dim_hora", "dim_canal", "dim_medio_pago", "dim_tienda",
    "dim_tienda_horario", "dim_producto", "dim_cliente", "fact_metas",
    "agg_ventas_dia", "agg_ventas_hora", "agg_pagos_dia",
    "agg_marcas_dia", "agg_tickets_hora_canal", "agg_pagos_dia_canal",
)


def copy_field(value):
    if value is None:
        return r"\N"
    return (str(value).replace("\\", "\\\\").replace("\t", r"\t")
            .replace("\n", r"\n").replace("\r", r"\r"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--secret-name")
    group.add_argument("--local-database")
    args, _ = parser.parse_known_args()
    datasets = {name: ds.dataset(f"{args.gold.rstrip('/')}/{name}", format="parquet")
                for name in TABLES}
    spark = SparkSession.builder.appName("ceiba-load-serving").getOrCreate()
    jvm = spark.sparkContext._jvm
    props = jvm.java.util.Properties()
    if args.secret_name:
        import boto3
        secret = json.loads(boto3.client("secretsmanager").get_secret_value(
            SecretId=args.secret_name)["SecretString"])
        url = f"jdbc:postgresql://{secret['host']}:{secret.get('port', 5432)}/{secret['dbname']}"
        props.setProperty("user", secret["username"])
        props.setProperty("password", secret["password"])
        props.setProperty("sslmode", "require")
    else:
        url = f"jdbc:postgresql://127.0.0.1:5432/{args.local_database}"
        props.setProperty("user", "postgres")

    conn = jvm.org.postgresql.Driver().connect(url, props)
    try:
        conn.setAutoCommit(False)
        stmt = conn.createStatement()
        stmt.execute("TRUNCATE " + ", ".join("dw." + name for name in TABLES))
        for name, dataset in datasets.items():
            meta = stmt.executeQuery(f"SELECT * FROM dw.{name} LIMIT 0").getMetaData()
            columns = [meta.getColumnName(i + 1) for i in range(meta.getColumnCount())]
            if set(columns) != set(dataset.schema.names):
                raise ValueError(f"Esquema incompatible en {name}")
            copy = conn.getCopyAPI().copyIn(f"COPY dw.{name} ({','.join(columns)}) FROM STDIN")
            try:
                for batch in dataset.to_batches(columns=columns, batch_size=4096):
                    data = "".join("\t".join(copy_field(v) for v in row.values()) + "\n"
                                   for row in batch.to_pylist()).encode("utf8")
                    copy.writeToCopy(data, 0, len(data))
                rows_loaded = copy.endCopy()
                logger.info("%s: %d filas", name, rows_loaded)
            finally:
                if copy.isActive():
                    copy.cancelCopy()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
        spark.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
