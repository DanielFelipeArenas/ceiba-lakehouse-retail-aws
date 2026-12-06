"""Publica una instantánea Gold completa en PostgreSQL usando una transacción."""
import argparse
import json
import logging
import os

import pyarrow as pa
import pyarrow.csv as arrow_csv
import pyarrow.dataset as ds
from pyspark.sql import SparkSession

from src.common.publication import argumentos_job, leer_publicacion

logger = logging.getLogger(__name__)

TABLES = (
    "dim_fecha", "dim_hora", "dim_canal", "dim_medio_pago", "dim_tienda",
    "dim_tienda_horario", "dim_producto", "dim_cliente", "fact_metas",
    "agg_ventas_dia", "agg_ventas_hora", "agg_pagos_dia",
    "agg_marcas_dia", "agg_tickets_hora_canal", "agg_pagos_dia_canal",
)

# En el esquema compacto estos dos resúmenes se calculan desde sus tablas por canal.
DERIVED_TABLES = ("agg_ventas_hora", "agg_pagos_dia")
INDEX_ORDER = {
    "dim_fecha": "fecha_sk",
    "dim_hora": "hora_sk",
    "dim_canal": "canal_sk",
    "dim_medio_pago": "medio_pago_sk",
    "dim_tienda": "tienda_sk",
    "dim_tienda_horario": "tienda_sk, dia_semana",
    "dim_producto": "producto_sk",
    "dim_cliente": "cliente_sk",
    "fact_metas": "fecha_sk, tienda_sk",
    "agg_ventas_dia": "fecha_sk, tienda_sk, canal_sk, categoria",
    "agg_ventas_hora": "fecha_sk, hora_sk, tienda_sk",
    "agg_pagos_dia": "fecha_sk, tienda_sk, medio_pago_sk",
    "agg_marcas_dia": "fecha_sk, tienda_sk, canal_sk, marca, es_marca_propia",
    "agg_tickets_hora_canal": "fecha_sk, hora_sk, tienda_sk, canal_sk",
    "agg_pagos_dia_canal": "fecha_sk, tienda_sk, canal_sk, medio_pago_sk",
}


def copy_batch(batch):
    # PostgreSQL distingue NULL (campo vacío) de cadena vacía (campo entre comillas).
    buffer = pa.BufferOutputStream()
    options = arrow_csv.WriteOptions(include_header=False, quoting_style="all_valid")
    arrow_csv.write_csv(batch, buffer, write_options=options)
    return buffer.getvalue().to_pybytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--gold", required=True)
    parser.add_argument("--publication-id")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--secret-name")
    group.add_argument("--local-database")
    parser.add_argument("--local-host", default="127.0.0.1")
    parser.add_argument("--local-port", type=int, default=5432)
    parser.add_argument("--local-user", default="postgres")
    parser.add_argument("--local-password-env", default="CEIBA_LOCAL_DATABASE_PASSWORD")
    args = argumentos_job(parser)
    spark = SparkSession.builder.appName("ceiba-load-serving").getOrCreate()
    try:
        cargar(spark, args)
    finally:
        spark.stop()


def cargar(spark, args):
    manifest = leer_publicacion(spark, args.gold, args.publication_id, "gold") if args.publication_id else None
    if manifest and not set(TABLES).issubset(manifest["tablas"]):
        raise ValueError("La publicación Gold está incompleta")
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
        url = f"jdbc:postgresql://{args.local_host}:{args.local_port}/{args.local_database}"
        props.setProperty("user", args.local_user)
        password = os.environ.get(args.local_password_env)
        if password:
            props.setProperty("password", password)

    conn = jvm.org.postgresql.Driver().connect(url, props)
    try:
        conn.setAutoCommit(False)
        stmt = conn.createStatement()
        # Serializa carga y mantenimiento (migraciones/REINDEX) en este DW.
        stmt.execute("SELECT pg_advisory_xact_lock(1128612947, 1)")
        result = stmt.executeQuery("SELECT to_regclass('dw.control_publicacion') IS NOT NULL")
        result.next()
        has_control = result.getBoolean(1)
        result.close()
        if manifest and not has_control:
            raise ValueError("Aplicar 004_publication_control.sql al DW antes de iniciar la carga administrada")
        if has_control:
            # También serializa la primera publicación, cuando todavía no existe la fila.
            stmt.execute("LOCK TABLE dw.control_publicacion IN EXCLUSIVE MODE")
            if manifest:
                update = conn.prepareStatement("""
                    INSERT INTO dw.control_publicacion AS prev (ejecucion, snapshot_ms, fecha_corte)
                    VALUES (?, ?, CAST(? AS date))
                    ON CONFLICT (singleton) DO UPDATE SET ejecucion = excluded.ejecucion,
                        snapshot_ms = excluded.snapshot_ms, fecha_corte = excluded.fecha_corte
                    WHERE excluded.fecha_corte >= prev.fecha_corte AND
                        (excluded.snapshot_ms > prev.snapshot_ms OR
                         (excluded.snapshot_ms = prev.snapshot_ms AND excluded.ejecucion = prev.ejecucion))
                """)
                try:
                    update.setString(1, manifest["ejecucion"])
                    update.setLong(2, manifest["snapshot_ms"])
                    update.setString(3, manifest["fecha_corte"])
                    if update.executeUpdate() != 1:
                        raise ValueError("El DW ya tiene una publicación posterior o incompatible")
                finally:
                    update.close()
            elif stmt.executeQuery("SELECT 1 FROM dw.control_publicacion").next():
                raise ValueError("Este DW ya requiere una publicación Gold identificada")
        views = set()
        result = stmt.executeQuery(
            "SELECT table_name FROM information_schema.views WHERE table_schema = 'dw'"
        )
        while result.next():
            views.add(result.getString(1))
        derived = views.intersection(DERIVED_TABLES)
        tables = [name for name in TABLES if name not in derived]
        pending_dimensions = []
        for name in tables:
            target = f"dw.{name}"
            stage = f"tmp_{name}"
            dataset = ds.dataset(f"{args.gold.rstrip('/')}/{name}", format="parquet")
            result = stmt.executeQuery(f"SELECT * FROM {target} LIMIT 0")
            meta = result.getMetaData()
            columns = [meta.getColumnName(i + 1) for i in range(meta.getColumnCount())]
            result.close()
            if set(columns) != set(dataset.schema.names):
                raise ValueError(f"Esquema incompatible en {name}")
            keys = INDEX_ORDER[name].split(", ")
            values = [c for c in columns if c not in keys]
            column_list = ", ".join(columns)
            stmt.execute(f"CREATE TEMP TABLE {stage} (LIKE {target}) ON COMMIT DROP")
            copy = conn.getCopyAPI().copyIn(f"COPY {stage} ({column_list}) FROM STDIN WITH (FORMAT CSV)")
            try:
                for batch in dataset.to_batches(columns=columns, batch_size=4096):
                    data = copy_batch(batch)
                    copy.writeToCopy(data, 0, len(data))
                rows_loaded = copy.endCopy()
                logger.info("%s: %d filas en Gold", name, rows_loaded)
            finally:
                if copy.isActive():
                    copy.cancelCopy()
            stmt.execute(f"ANALYZE {stage}")
            duplicates = stmt.executeQuery(
                f"SELECT 1 FROM {stage} GROUP BY {INDEX_ORDER[name]} HAVING count(*) > 1 LIMIT 1"
            )
            if duplicates.next():
                raise ValueError(f"Claves duplicadas en Gold: {name}")
            duplicates.close()
            match = " AND ".join(f"d.{c} = s.{c}" for c in keys)
            differs = " OR ".join(f"d.{c} IS DISTINCT FROM s.{c}" for c in values)
            update = ", ".join(f"{c} = excluded.{c}" for c in values)
            selected = ", ".join(f"s.{c}" for c in columns)
            stmt.execute(f"INSERT INTO {target} ({column_list}) SELECT {selected} FROM {stage} s "
                         f"LEFT JOIN {target} d ON {match} WHERE d.{keys[0]} IS NULL OR {differs} "
                         f"ORDER BY " + ", ".join(f"s.{c}" for c in keys) +
                         f" ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {update}")
            delete = f"DELETE FROM {target} d WHERE NOT EXISTS (SELECT 1 FROM {stage} s WHERE {match})"
            if name.startswith("dim_"):
                pending_dimensions.append((stage, delete))
            else:
                stmt.execute(delete)
                stmt.execute(f"TRUNCATE {stage}")
        # Eliminar primero los hechos y las dimensiones hijas para respetar las claves foráneas.
        for stage, delete in reversed(pending_dimensions):
            stmt.execute(delete)
            stmt.execute(f"TRUNCATE {stage}")
        if manifest:
            leer_publicacion(spark, args.gold, args.publication_id, "gold")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
