"""Glue 5.0 Silver v0 pipeline; source-specific aliases remain configurable."""

import argparse
import logging
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if REPO_ROOT.exists():
    sys.path.insert(0, str(REPO_ROOT))

from pyspark import StorageLevel
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from src.common.conteos import contar, guardar_markdown
from src.silver.reglas import (
    auditar_nulos_y_conversiones,
    deduplicar_exactas,
    deduplicar_versiones,
    marcar_anuladas,
    normalizar_cliente,
    normalizar_divipola,
    normalizar_tienda,
    seleccionar_tienda_vigente,
    retirar_pii_cliente,
    separar_filas_invalidas,
    tipar_detalle,
    tipar_factura,
    tipar_pago,
)

logger = logging.getLogger(__name__)


SOURCE_ALIASES = {
    "factura": {"factura", "facturas", "facturas.csv", "ventas.jsonl", "ventas_sep2026.csv"},
    "detalle_factura": {"detalle_factura", "detalle_factura.csv", "detalle_sep2026.csv"},
    "pago_factura": {"pago_factura", "pagos_factura", "pagos_factura.csv", "pagos_sep2026.csv"},
    "cliente": {"cliente", "clientes", "clientes.csv", "clientes.jsonl", "clientes_sep2026.csv"},
    "tienda": {"tienda", "tienda.csv"},
    "zona_comercial": {"zona_comercial", "zona_comercial.csv"},
    "caja": {"caja", "caja.csv"},
}

SOURCE_COLUMNS = {
    "factura": [
        "cod_tienda", "prefijo", "numero", "cufe", "fecha_hora", "num_caja",
        "cod_canal", "cliente_tipo_doc", "cliente_num_doc", "subtotal", "descuento",
        "iva", "total", "estado", "updated_at",
    ],
    "detalle_factura": [
        "cod_tienda", "prefijo", "numero", "linea", "sku", "cantidad",
        "precio_unitario", "descuento_linea", "iva_linea", "total_linea",
    ],
    "pago_factura": [
        "cod_tienda", "prefijo", "numero", "secuencia", "cod_medio_pago", "valor",
        "franquicia", "cuotas", "num_autorizacion",
    ],
    "cliente": [
        "tipo_documento", "numero_documento", "nombres", "apellidos", "razon_social",
        "email", "celular", "fecha_nacimiento", "genero", "cod_municipio_dane",
        "autoriza_datos", "fecha_registro", "updated_at",
    ],
    "tienda": [
        "cod_tienda", "nombre", "formato", "cod_zona", "cod_municipio_dane", "direccion",
        "barrio", "latitud", "longitud", "area_venta_m2", "estado", "fecha_apertura",
        "fecha_cierre", "telefono", "updated_at",
    ],
    "zona_comercial": ["cod_zona", "nombre", "gerente_zona", "activa"],
    "caja": ["cod_tienda", "num_caja", "tipo", "serial_equipo", "activa"],
}

CONTROL_COLUMNS = ["_origen", "_fuente", "_lote", "_fecha_ingesta", "_hash_registro"]
TEMP_PREFIXES = ("_raw_", "_conversion_fallida_", "_rank_", "_rn_")


def resolve_hash_key(secret_id: str | None) -> str:
    """Load the HMAC key from a local environment variable or Secrets Manager."""
    key = os.environ.get("CLIENTE_HASH_HMAC_KEY")
    if not key and secret_id:
        import boto3

        response = boto3.client("secretsmanager").get_secret_value(SecretId=secret_id)
        secret = response.get("SecretString")
        if secret:
            try:
                parsed = json.loads(secret)
                key = parsed.get("hmac_key") if isinstance(parsed, dict) else secret
            except json.JSONDecodeError:
                key = secret
    if not key:
        raise ValueError(
            "Defina CLIENTE_HASH_HMAC_KEY solo localmente o --hash-secret-id para Secrets Manager; "
            "no pase la clave como argumento ni la guarde en Git."
        )
    if len(key.encode("utf-8")) < 32:
        raise ValueError("La clave HMAC de cliente debe tener al menos 32 bytes")
    return key


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bronze-database", help="Base Iceberg de Aura en glue_catalog")
    parser.add_argument("--input", default="data/bronze_sim")
    parser.add_argument("--output", default="data/silver_local")
    parser.add_argument("--cuarentena", default=None)
    parser.add_argument("--divipola", default=None, help="CSV del catálogo convertido desde XLSX")
    parser.add_argument("--hash-secret-id", default=None, help="Id del secreto HMAC en Secrets Manager")
    parser.add_argument("--fecha-referencia", default=None, help="Fecha estable para rango_edad (AAAA-MM-DD)")
    parser.add_argument(
        "--timezone-bronze", default=None,
        help="Zona de timestamps Bronze sin offset; confirmar con Aura antes de definirla",
    )
    parser.add_argument("--evidencia", default="docs/Evidences/silver_v0_conteos.md")
    parser.add_argument(
        "--estados-anulados",
        required=True,
        help="Estados a marcar como anulados; confirmar su significado antes de fijar este valor",
    )
    args, _unknown_args = parser.parse_known_args()

    if args.bronze_database and (not args.divipola or args.output == "data/silver_local"):
        parser.error("El catálogo requiere --divipola y --output explícitos")
    hash_key = resolve_hash_key(args.hash_secret_id)
    quarantine_root = args.cuarentena or f"{args.output}/_quarantine"
    spark = (
        SparkSession.builder.appName("ceiba-to-silver-v0")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "static")
        .getOrCreate()
    )
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "static")
    spark.sparkContext.setLogLevel("ERROR")
    all_rows = None if args.bronze_database else spark.read.parquet(args.input)
    counts: list[tuple[str, int]] = []
    source_frames = []

    def source(table: str, required: bool = True):
        if args.bronze_database:
            df = spark.table(f"glue_catalog.`{args.bronze_database}`.`{table}`")
            missing_controls = set(CONTROL_COLUMNS) - set(df.columns)
            if missing_controls:
                raise ValueError(f"{table}: faltan metadatos de Bronze {missing_controls}")
        else:
            df = all_rows.filter(F.lower(F.col("_fuente")).isin(*SOURCE_ALIASES[table]))
        if not df.take(1):
            if required:
                raise ValueError(f"No se encontró _fuente compatible con {table} en {args.input}")
            return None
        expected = SOURCE_COLUMNS[table]
        missing = [column for column in expected if column not in df.columns]
        if missing:
            raise ValueError(f"Faltan columnas de {table} en Bronze: {missing}")
        selected = expected + [column for column in CONTROL_COLUMNS if column in df.columns]
        selected_df = df.select(*selected).persist(StorageLevel.MEMORY_AND_DISK)
        source_frames.append(selected_df)
        return selected_df

    def clean_auxiliary(df):
        temp = [column for column in df.columns if column.startswith(TEMP_PREFIXES)]
        return df.drop(*temp)

    def quarantine(df, table: str, label: str) -> int:
        rows = df.count()
        counts.append((f"{table}: filas en cuarentena ({label})", rows))
        clean_auxiliary(df).write.mode("overwrite").parquet(f"{quarantine_root}/{table}/{label}")
        if df.storageLevel != StorageLevel.NONE:
            df.unpersist()
        return rows

    # Facturas: auditar casteos/llaves y separar inválidas antes de deduplicar.
    factura_input = source("factura")
    factura = tipar_factura(factura_input, hash_key, args.timezone_bronze)
    auditar_nulos_y_conversiones(
        factura,
        "factura",
        ["cod_tienda", "prefijo", "numero", "fecha_hora", "total"],
        counts,
    )
    factura, invalid = separar_filas_invalidas(
        factura,
        ["cod_tienda", "prefijo", "numero", "fecha_hora"],
        ["numero", "num_caja", "subtotal", "descuento", "iva", "total", "fecha_hora", "updated_at"],
    )
    quarantine(invalid, "factura", "invalid_cast_or_key")
    contar(factura, "factura: filas válidas antes de deduplicar", counts)
    factura = marcar_anuladas(factura, args.estados_anulados.split(","))
    if "estado" in factura.columns:
        states = {
            row["estado"]: row["count"]
            for row in factura.groupBy("estado").count().collect()
        }
        counts.append(("factura: estado A observado (interpretación provisional)", int(states.get("A", 0))))
        counts.append(("factura: estado nulo observado", int(states.get(None, 0))))
    factura, exactas = deduplicar_exactas(factura)
    counts.append(("factura: duplicados exactos eliminados dentro de fuente/lote", exactas))
    factura, versionadas, ambiguas, versiones_ambiguas = deduplicar_versiones(
        factura, ["cod_tienda", "prefijo", "numero"]
    )
    counts.append(("factura: versiones descartadas fuera de cuarentena", versionadas))
    counts.append(("factura: grupos ambiguos en cuarentena", ambiguas))
    quarantine(versiones_ambiguas, "factura", "ambiguous_versions")

    if "factura_id" in factura.columns:
        collision_keys = (
            factura.groupBy("factura_id")
            .count()
            .filter(F.col("count") > 1)
            .select("factura_id")
        )
        collision_rows = factura.join(collision_keys, "factura_id", "inner")
        counts.append(("factura: llaves factura_id colisionadas", collision_keys.count()))
        quarantine(collision_rows, "factura", "factura_id_collision")
        factura = factura.join(collision_keys, "factura_id", "left_anti")
    contar(factura, "factura: candidatas Silver", counts)

    invoice_keys = ["cod_tienda", "prefijo", "numero"]
    # Auditar cliente mientras existen los campos de origen, y retirar PII antes de cuarentena/escritura.
    cliente_input = source("cliente")
    cliente = normalizar_cliente(
        cliente_input,
        hash_key,
        args.fecha_referencia,
        args.timezone_bronze,
        retirar_pii=False,
    )
    auditar_nulos_y_conversiones(
        cliente,
        "cliente",
        ["tipo_documento", "numero_documento", "fecha_nacimiento", "fecha_registro"],
        counts,
    )
    cliente, cliente_invalido = separar_filas_invalidas(
        cliente, ["tipo_documento", "cliente_hash"], ["updated_at", "fecha_nacimiento", "fecha_registro"]
    )
    quarantine(
        retirar_pii_cliente(cliente_invalido),
        "cliente",
        "missing_document_or_hash",
    )
    cliente = retirar_pii_cliente(cliente)
    if "numero_documento" in cliente.columns or "numero_documento_normalizado" in cliente.columns:
        raise RuntimeError("El documento en claro sigue en la salida de cliente")
    contar(cliente, "cliente: filas sin PII en claro", counts)
    cliente, exactas = deduplicar_exactas(cliente)
    counts.append(("cliente: duplicados exactos eliminados dentro de fuente/lote", exactas))
    cliente, versionadas, ambiguas, versiones_ambiguas = deduplicar_versiones(
        cliente, ["tipo_documento", "cliente_hash"]
    )
    counts.append(("cliente: versiones descartadas fuera de cuarentena", versionadas))
    counts.append(("cliente: grupos ambiguos en cuarentena", ambiguas))
    quarantine(versiones_ambiguas, "cliente", "ambiguous_versions")

    # Las ventas sin documento son consumidor final; los hashes presentes deben resolver a cliente.
    client_hashes = (
        cliente.filter(F.col("cliente_hash").isNotNull())
        .select("cliente_hash")
        .distinct()
    )
    missing_client = factura.filter(F.col("cliente_hash").isNotNull()).join(
        client_hashes, "cliente_hash", "left_anti"
    )
    quarantine(missing_client, "factura", "client_hash_not_found")
    missing_count = missing_client.count()
    counts.append(("factura: referencias cliente_hash sin dimensión cliente", missing_count))
    if missing_count:
        identified = factura.filter(F.col("cliente_hash").isNotNull()).join(
            client_hashes, "cliente_hash", "left_semi"
        )
        consumers = factura.filter(F.col("cliente_hash").isNull())
        factura = identified.unionByName(consumers, allowMissingColumns=True)

    invoice_calendar = factura.select(*invoice_keys, "anio", "mes")

    # Detalle y pagos: errores, versiones ambiguas y referencias faltantes van a cuarentena.
    outputs = {}
    for table, transform, key_columns, cast_columns in (
        (
            "detalle_factura",
            tipar_detalle,
            invoice_keys + ["linea"],
            ["numero", "linea", "cantidad", "precio_unitario", "descuento_linea", "iva_linea", "total_linea"],
        ),
        (
            "pago_factura",
            tipar_pago,
            invoice_keys + ["secuencia"],
            ["numero", "secuencia", "valor", "cuotas"],
        ),
    ):
        table_input = source(table)
        df = transform(table_input)
        auditar_nulos_y_conversiones(df, table, key_columns + cast_columns, counts)
        df, invalid = separar_filas_invalidas(df, key_columns, cast_columns)
        quarantine(invalid, table, "invalid_cast_or_key")
        contar(df, f"{table}: filas válidas antes de deduplicar", counts)
        df, exactas = deduplicar_exactas(df)
        counts.append((f"{table}: duplicados exactos eliminados dentro de fuente/lote", exactas))
        df, versionadas, ambiguas, ambiguous_rows = deduplicar_versiones(df, key_columns)
        counts.append((f"{table}: versiones descartadas fuera de cuarentena", versionadas))
        counts.append((f"{table}: grupos ambiguos en cuarentena", ambiguas))
        quarantine(ambiguous_rows, table, "ambiguous_versions")
        before_join = df.count()
        joined = df.join(invoice_calendar, invoice_keys, "left")
        unmatched = joined.filter(F.col("anio").isNull())
        quarantine(unmatched, table, "invoice_not_found")
        joined = joined.filter(F.col("anio").isNotNull())
        counts.append((f"{table}: filas sin factura en cuarentena", before_join - joined.count()))
        contar(joined, f"{table}: salida candidata", counts)
        outputs[table] = joined

    contar(cliente, "cliente: salida Silver", counts)
    contar(factura, "factura: salida Silver", counts)
    for table, df in {"factura": factura, **outputs}.items():
        clean_auxiliary(df).write.mode("overwrite").partitionBy("anio", "mes").parquet(
            f"{args.output}/{table}"
        )
    clean_auxiliary(cliente).write.mode("overwrite").parquet(f"{args.output}/cliente")

    # Silver de tiendas requiere el CSV DIVIPOLA preparado por la ingesta de catálogos.
    tienda_input = source("tienda", required=bool(args.bronze_database))
    if tienda_input is not None and args.divipola:
        tienda_input, descartadas, invalidas, ambiguas = seleccionar_tienda_vigente(
            tienda_input, args.timezone_bronze
        )
        counts.append(("tienda: versiones anteriores o repetidas", descartadas))
        quarantine(invalidas, "tienda", "invalid_cast_or_key")
        quarantine(ambiguas, "tienda", "ambiguous_versions")
        zona_input = source("zona_comercial")
        caja_input = source("caja")
        divipola_raw = (
            spark.read.option("header", True)
            .option("inferSchema", False)
            .option("encoding", "UTF-8")
            .csv(args.divipola)
        )
        divipola = normalizar_divipola(divipola_raw)
        duplicated_dane = (
            divipola.groupBy("cod_municipio_dane")
            .count()
            .filter(F.col("count") > 1)
        )
        if duplicated_dane.count():
            raise ValueError("DIVIPOLA contiene códigos de municipio repetidos")
        tienda = normalizar_tienda(
            tienda_input, divipola, zona_input, caja_input, args.timezone_bronze
        )
        bad_geo = tienda.filter(
            F.col("municipio").isNull()
            | F.col("departamento").isNull()
            | F.col("region").isNull()
            | F.col("zona").isNull()
            | F.col("cod_municipio_dane").isNull()
        ).withColumn("_cuarentena_motivo", F.lit("missing_divipola_or_zone"))
        quarantine(bad_geo, "tienda", "missing_divipola_or_zone")
        tienda = tienda.join(bad_geo.select("cod_tienda"), "cod_tienda", "left_anti")
        contar(tienda, "tienda: códigos normalizados y DIVIPOLA cruzado", counts)
        clean_auxiliary(tienda).write.mode("overwrite").parquet(f"{args.output}/tienda")
    elif tienda_input is not None:
        logger.warning(
            "[omitido] Silver de tienda requiere --divipola; "
            "no se asumió el formato Bronze del catálogo de Aura."
        )

    if args.bronze_database:
        for table, keys in {
            "canal_venta": ["cod_canal"], "medio_pago": ["cod_medio_pago"],
            "marca": ["cod_marca"], "categoria": ["cod_categoria"],
            "producto": ["sku"], "horario_tienda": ["cod_tienda", "dia_semana", "vigente_desde"],
        }.items():
            frame = spark.table(f"glue_catalog.`{args.bronze_database}`.`{table}`")
            latest, _, _, conflicts = deduplicar_versiones(frame, keys)
            quarantine(conflicts, table, "ambiguous_versions")
            latest.drop(*CONTROL_COLUMNS, "_source_file", "_ingested_at", "_batch_id").write.mode(
                "overwrite"
            ).parquet(f"{args.output}/{table}")
            latest.unpersist()
        divipola.write.mode("overwrite").parquet(f"{args.output}/divipola")

    for df in (factura, cliente, *outputs.values(), *source_frames):
        if hasattr(df, "unpersist"):
            df.unpersist()
    if args.bronze_database:
        for label, count in counts:
            logger.info(f"{label}: {count}")
    else:
        guardar_markdown(counts, args.evidencia, args.output)
    spark.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()


