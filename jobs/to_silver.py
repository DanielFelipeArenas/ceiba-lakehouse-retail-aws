"""Glue 5.0 Silver v0 pipeline; source-specific aliases remain configurable.  reglas"""

import argparse
import json
import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path

try:
    import boto3
except ModuleNotFoundError:
    boto3 = None

from pyspark import StorageLevel
from pyspark.sql import Observation, SparkSession
from pyspark.sql import functions as F

from src.common.conteos import contar, guardar_markdown
from src.common.publication import (
    argumentos_job,
    escribir_mensual,
    iniciar_publicacion,
    publicar,
)
from src.silver.rules import (
    auditar_nulos_y_conversiones,
    deduplicar_exactas,
    deduplicar_versiones,
    marcar_anuladas,
    normalizar_cliente,
    normalizar_divipola,
    normalizar_tienda,
    retirar_pii_cliente,
    seleccionar_tienda_vigente,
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
        if boto3 is None:
            raise RuntimeError("La lectura de Secrets Manager requiere boto3")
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
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--bronze-database", help="Base Iceberg de Aura en glue_catalog")
    parser.add_argument("--snapshot-at", type=datetime.fromisoformat, help="Instante de Bronze con zona horaria")
    parser.add_argument("--publication-id", help="Nombre de la ejecución administrada")
    parser.add_argument("--input", default="data/bronze_sim")
    parser.add_argument("--input-completo", action="store_true",
                        help="Exige maestros y DIVIPOLA al leer Parquet local para producir las 12 tablas")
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
    parser.add_argument("--estados-vigentes", default="E", help="Estados vigentes separados por coma")
    parser.add_argument(
        "--estados-anulados",
        required=True,
        help="Estados a marcar como anulados; confirmar su significado antes de fijar este valor",
    )
    args = argumentos_job(parser)
    if args.snapshot_at and args.snapshot_at.tzinfo is None:
        parser.error("--snapshot-at requiere zona horaria")
    if args.publication_id and not (args.bronze_database and args.fecha_referencia and args.snapshot_at):
        parser.error("Una publicación requiere catálogo, fecha de referencia e instante Bronze")
    if args.fecha_referencia:
        date.fromisoformat(args.fecha_referencia)

    if args.bronze_database and (not args.divipola or args.output == "data/silver_local"):
        parser.error("El catálogo requiere --divipola y --output explícitos")
    if args.input_completo and (not args.divipola or args.bronze_database):
        parser.error("--input-completo requiere Parquet local y --divipola")
    hash_key = resolve_hash_key(args.hash_secret_id)
    spark = SparkSession.builder.appName("ceiba-to-silver-v0").getOrCreate()
    try:
        construir_silver(spark, args, hash_key)
    finally:
        spark.stop()


def preparar_facturas(factura_input, args, hash_key, counts, quarantine, source_frames):
    # Facturas: auditar casteos/llaves y separar inválidas antes de deduplicar.
    factura = tipar_factura(factura_input, hash_key, args.timezone_bronze)
    auditar_nulos_y_conversiones(
        factura,
        "factura",
        ["cod_tienda", "prefijo", "numero", "fecha_hora", "total"],
        counts,
    )
    factura = drop_raw_columns(factura)
    factura, invalid = separar_filas_invalidas(
        factura,
        ["cod_tienda", "prefijo", "numero"],
        ["numero", "updated_at"],
    )
    quarantine(invalid, "factura", "invalid_cast_or_key")
    factura = marcar_anuladas(factura, args.estados_anulados.split(","), args.estados_vigentes.split(","))
    estados = Observation()
    factura = factura.observe(estados, F.count("*").alias("candidatas"),
                              F.count_if(F.col("es_anulada")).alias("anuladas"),
                              F.count_if(F.col("estado").isNull()).alias("sin_estado"),
                              F.count_if(F.col("es_anulada").isNull()).alias("sin_clasificar"))
    factura, exactas = deduplicar_exactas(factura)
    for label, value in estados.get.items():
        counts.append((f"factura antes de deduplicar: {label}", value))
    factura_input.unpersist()
    counts.append(("factura: duplicados exactos eliminados dentro de fuente/lote", exactas))
    factura, versionadas, ambiguas, versiones_ambiguas = deduplicar_versiones(
        factura, ["cod_tienda", "prefijo", "numero"]
    )
    counts.append(("factura: versiones descartadas fuera de cuarentena", versionadas))
    counts.append(("factura: grupos ambiguos en cuarentena", ambiguas))
    quarantine(versiones_ambiguas, "factura", "ambiguous_versions", known_rows=0 if not ambiguas else None)
    versionada = factura
    # Clasificar los atributos de la versión ganadora evita recuperar una venta
    # antigua cuando la corrección más reciente tiene un importe o fecha ilegible.
    factura, invalid = separar_filas_invalidas(
        factura, ["fecha_hora", "total"], ["num_caja", "subtotal", "descuento", "iva", "total", "fecha_hora"]
    )
    quarantine(invalid, "factura", "invalid_current_values")
    motivo = (F.when(F.col("es_anulada").isNull(), "estado_desconocido")
              .when(F.col("_identidad_incompleta"), "identidad_incompleta"))
    factura = factura.withColumn("_cuarentena_motivo", motivo).drop("_identidad_incompleta")
    quarantine(factura.filter(F.col("_cuarentena_motivo").isNotNull()), "factura", "invalid_business_fields")
    factura = factura.filter(F.col("_cuarentena_motivo").isNull()).drop("_cuarentena_motivo")
    factura = silver_output(factura).persist()
    source_frames.append(factura)
    collisions = (factura.groupBy("factura_id").count()
                  .filter(F.col("count") > 1).select("factura_id"))
    if collisions.isEmpty():
        quarantine(factura.limit(0), "factura", "factura_id_collision", known_rows=0)
    else:
        quarantine(factura.join(collisions, "factura_id", "left_semi"),
                   "factura", "factura_id_collision")
        factura = factura.join(collisions, "factura_id", "left_anti")
    versionada.unpersist()
    contar(factura, "factura: candidatas Silver", counts)
    return factura


def preparar_clientes(cliente_input, args, hash_key, counts, quarantine):
    # Auditar cliente mientras existen los campos de origen, y retirar PII antes de cuarentena/escritura.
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
    cliente = drop_raw_columns(cliente)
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
    cliente_input.unpersist()
    counts.append(("cliente: duplicados exactos eliminados dentro de fuente/lote", exactas))
    cliente, versionadas, ambiguas, versiones_ambiguas = deduplicar_versiones(
        cliente, ["tipo_documento", "cliente_hash"]
    )
    counts.append(("cliente: versiones descartadas fuera de cuarentena", versionadas))
    counts.append(("cliente: grupos ambiguos en cuarentena", ambiguas))
    quarantine(versiones_ambiguas, "cliente", "ambiguous_versions", known_rows=0 if not ambiguas else None)
    return cliente


def clean_auxiliary(df):
    temp = [column for column in df.columns if column.startswith(TEMP_PREFIXES)]
    return df.drop(*temp)


def silver_output(df):
    """Keep business attributes and compact batch lineage, not Bronze hashes."""
    df = clean_auxiliary(df)
    return df.drop(*[column for column in CONTROL_COLUMNS
                     if column in df.columns and column != "_lote"])


def drop_raw_columns(df):
    """Raw text copies are needed for conversion metrics, not later shuffles."""
    return df.drop(*[column for column in df.columns if column.startswith("_raw_")])



def preparar_hijos(source, invoice_calendar, invoice_keys, counts, quarantine, output):
    # Detalle y pagos: errores, versiones ambiguas y referencias faltantes van a cuarentena.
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
        df = drop_raw_columns(df)
        df, invalid = separar_filas_invalidas(df, key_columns, [c for c in cast_columns if c in key_columns])
        quarantine(invalid, table, "invalid_cast_or_key")
        contar(df, f"{table}: filas válidas antes de deduplicar", counts)
        df, exactas = deduplicar_exactas(df)
        table_input.unpersist()
        counts.append((f"{table}: duplicados exactos eliminados dentro de fuente/lote", exactas))
        df, versionadas, ambiguas, ambiguous_rows = deduplicar_versiones(df, key_columns)
        counts.append((f"{table}: versiones descartadas fuera de cuarentena", versionadas))
        counts.append((f"{table}: grupos ambiguos en cuarentena", ambiguas))
        quarantine(ambiguous_rows, table, "ambiguous_versions", known_rows=0 if not ambiguas else None)
        versionada = df
        required_fields = (["sku", "cantidad", "precio_unitario", "descuento_linea", "iva_linea", "total_linea"]
                           if table == "detalle_factura" else ["cod_medio_pago", "valor"])
        df, invalid = separar_filas_invalidas(df, required_fields, [c for c in cast_columns if c not in key_columns])
        quarantine(invalid, table, "missing_business_fields")
        joined = (silver_output(df).join(invoice_calendar, invoice_keys, "left")
                  .persist(StorageLevel.MEMORY_AND_DISK))
        try:
            stats = joined.agg(F.count("*").alias("total"),
                               F.count_if(F.col("anio").isNull()).alias("missing")).first()
            versionada.unpersist()
            quarantine(joined.filter(F.col("anio").isNull()), table, "invoice_not_found",
                       known_rows=stats.missing)
            counts.append((f"{table}: filas sin factura en cuarentena", stats.missing))
            counts.append((f"{table}: salida Silver", stats.total - stats.missing))
            escribir_mensual(joined.filter(F.col("anio").isNotNull()), f"{output}/{table}")
        finally:
            joined.unpersist()
            versionada.unpersist()



def publicar_tiendas(spark, args, source, counts, quarantine, source_frames, completo):
    tienda_input = source("tienda", required=completo)
    if tienda_input is not None and args.divipola:
        entrada = Observation()
        tienda_input, descartadas, invalidas, ambiguas = seleccionar_tienda_vigente(
            tienda_input.observe(entrada, F.count("*").alias("filas")), args.timezone_bronze
        )
        source_frames.append(tienda_input)
        counts.append(("tienda: entrada Bronze", entrada.get["filas"]))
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
        if not duplicated_dane.isEmpty():
            raise ValueError("DIVIPOLA contiene códigos de municipio repetidos")
        tienda = normalizar_tienda(
            tienda_input, divipola, zona_input, caja_input, args.timezone_bronze,
            catalogo_normalizado=True, incluir_diagnostico=True,
        )
        invalid_geo = (
            F.col("municipio").isNull()
            | F.col("departamento").isNull()
            | F.col("region").isNull()
            | F.col("zona").isNull()
            | F.col("cod_municipio_dane").isNull()
        )
        quarantine(tienda.filter(invalid_geo).withColumn("_cuarentena_motivo", F.lit("missing_divipola_or_zone")),
                   "tienda", "missing_divipola_or_zone")
        tienda = tienda.filter(~invalid_geo)
        quarantine(tienda.filter(F.col("_campos_invalidos") != "")
                   .withColumnRenamed("_campos_invalidos", "_cuarentena_motivo"),
                   "tienda", "invalid_attributes")
        tienda = tienda.filter(F.col("_campos_invalidos") == "").drop("_campos_invalidos")
        contar(tienda, "tienda: salida Silver", counts)
        clean_auxiliary(tienda).write.mode("overwrite").parquet(f"{args.output}/tienda")
        if completo:
            divipola.write.mode("overwrite").parquet(f"{args.output}/divipola")
        for df in source_frames:
            df.unpersist()
        source_frames.clear()
    elif tienda_input is not None:
        logger.warning(
            "[omitido] Silver de tienda requiere --divipola; "
            "no se asumió el formato Bronze del catálogo de Aura."
        )


def publicar_maestros(args, local_source, bronze, quarantine, counts):
    if args.input_completo:
        contrato = Path(__file__).resolve().parents[1] / "config" / "ingestion_sources.json"
        tablas_locales = json.loads(contrato.read_text(encoding="utf-8"))["tables"]
    for table, keys in {
        "canal_venta": ["cod_canal"], "medio_pago": ["cod_medio_pago"],
        "marca": ["cod_marca"], "categoria": ["cod_categoria"],
        "producto": ["sku"], "horario_tienda": ["cod_tienda", "dia_semana", "vigente_desde"],
    }.items():
        if args.bronze_database:
            frame = bronze(table)
            if set(CONTROL_COLUMNS) - set(frame.columns):
                raise ValueError(f"Metadatos incompletos en el maestro {table}")
        else:
            frame = (local_source({table, f"{table}.csv"})
                     .select(*tablas_locales[table]["columns"], *CONTROL_COLUMNS))
            if frame.isEmpty():
                raise ValueError(f"El Parquet completo requiere el maestro {table}")
        for code in ("cod_tienda", "cod_canal", "cod_medio_pago", "sku"):
            if code in keys:
                frame = frame.withColumn(code, F.upper(F.trim(code)))
        entrada = Observation()
        latest, discarded, groups, conflicts = deduplicar_versiones(
            frame.observe(entrada, F.count("*").alias("filas")), keys
        )
        counts.append((f"{table}: entrada Bronze", entrada.get["filas"]))
        counts.append((f"{table}: versiones anteriores o repetidas", discarded))
        quarantine(conflicts, table, "ambiguous_versions", known_rows=0 if not groups else None)
        salida = Observation()
        latest.drop(*CONTROL_COLUMNS, "_source_file", "_ingested_at", "_batch_id").observe(
            salida, F.count("*").alias("filas")
        ).write.mode(
            "overwrite"
        ).parquet(f"{args.output}/{table}")
        counts.append((f"{table}: salida Silver", salida.get["filas"]))
        latest.unpersist()


def construir_silver(spark, args, hash_key):
    snapshot_at = args.snapshot_at or datetime.now(timezone.utc)
    snapshot_ms = int(snapshot_at.timestamp() * 1000)
    manifest = {"capa": "silver", "ejecucion": args.publication_id, "snapshot_ms": snapshot_ms,
                "fecha_corte": args.fecha_referencia, "database": args.bronze_database,
                "divipola": args.divipola, "estados_anulados": args.estados_anulados,
                "estados_vigentes": args.estados_vigentes, "zona": args.timezone_bronze}
    if not iniciar_publicacion(spark, args.output, manifest if args.publication_id else None):
        return

    def bronze(table):
        return (spark.read.option("as-of-timestamp", str(snapshot_ms))
                .table(f"glue_catalog.`{args.bronze_database}`.`{table}`"))

    quarantine_root = args.cuarentena or f"{args.output}/_quarantine"
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.adaptive.enabled", "true")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "static")
    spark.sparkContext.setLogLevel("WARN")
    all_rows = None if args.bronze_database else spark.read.parquet(args.input)
    counts: list[tuple[str, int]] = []
    source_frames = []

    local_names = {}
    if all_rows is not None:
        for row in all_rows.select("_fuente").distinct().collect():
            name = row["_fuente"]
            if name:
                local_names.setdefault(name.lower(), []).append(name)

    def local_source(aliases):
        names = [name for alias in aliases for name in local_names.get(alias, [])]
        return all_rows.filter(F.col("_fuente").isin(names))

    def source(table: str, required: bool = True):
        df = (bronze(table) if args.bronze_database else
              local_source(SOURCE_ALIASES[table]))
        if args.bronze_database or args.input_completo:
            missing_controls = set(CONTROL_COLUMNS) - set(df.columns)
            if missing_controls:
                raise ValueError(f"{table}: faltan metadatos de Bronze {missing_controls}")
        expected = SOURCE_COLUMNS[table]
        missing = [column for column in expected if column not in df.columns]
        if missing:
            if not required and df.isEmpty():
                return None
            raise ValueError(f"Faltan columnas de {table} en Bronze: {missing}")
        selected = expected + [column for column in CONTROL_COLUMNS if column in df.columns]
        selected_df = df.select(*selected).persist(StorageLevel.MEMORY_AND_DISK)
        if table not in {"factura", "cliente", "detalle_factura", "pago_factura"} and selected_df.isEmpty():
            selected_df.unpersist()
            if not required:
                return None
            raise ValueError(f"La fuente requerida está vacía: {table}")
        source_frames.append(selected_df)
        return selected_df

    hadoop_path = spark._jvm.org.apache.hadoop.fs.Path
    quarantine_fs = hadoop_path(quarantine_root).getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())

    def quarantine(df, table: str, label: str, known_rows=None) -> int:
        destination = f"{quarantine_root}/{table}/{label}"
        try:
            rows = known_rows
            if rows is None and df.isEmpty():
                rows = 0
            if rows == 0:
                path = hadoop_path(destination)
                if quarantine_fs.exists(path) and not quarantine_fs.delete(path, True):
                    raise IOError(f"No se pudo retirar la cuarentena anterior: {destination}")
            else:
                observation = Observation()
                observed = clean_auxiliary(df).observe(observation, F.count("*").alias("rows"))
                observed.write.mode("overwrite").parquet(destination)
                rows = observation.get["rows"]
        finally:
            if df.storageLevel != StorageLevel.NONE:
                df.unpersist()
        counts.append((f"{table}: filas en cuarentena ({label})", rows))
        return rows

    factura = preparar_facturas(source("factura"), args, hash_key, counts, quarantine, source_frames)
    cliente = preparar_clientes(source("cliente"), args, hash_key, counts, quarantine)
    invoice_keys = ["cod_tienda", "prefijo", "numero"]
    # Las ventas sin documento son consumidor final; los hashes presentes deben resolver a cliente.
    client_hashes = (
        cliente.filter(F.col("cliente_hash").isNotNull())
        .select("cliente_hash")
    )
    missing_client = factura.filter(F.col("cliente_hash").isNotNull()).join(
        client_hashes, "cliente_hash", "left_anti"
    )
    missing_count = quarantine(missing_client, "factura", "client_hash_not_found")
    counts.append(("factura: referencias cliente_hash sin dimensión cliente", missing_count))
    if missing_count:
        identified = factura.filter(F.col("cliente_hash").isNotNull()).join(
            client_hashes, "cliente_hash", "left_semi"
        )
        consumers = factura.filter(F.col("cliente_hash").isNull())
        factura = identified.unionByName(consumers, allowMissingColumns=True)

    invoice_calendar = factura.select(*invoice_keys, "anio", "mes")

    # AQE decide si difundir el calendario según su tamaño real en cada lote.
    spark.conf.set("spark.sql.adaptive.autoBroadcastJoinThreshold", "64MB")
    invoice_calendar = invoice_calendar.persist()
    preparar_hijos(source, invoice_calendar, invoice_keys, counts, quarantine, args.output)
    invoice_calendar.unpersist()

    contar(cliente, "cliente: salida Silver", counts)
    contar(factura, "factura: salida Silver", counts)
    escribir_mensual(silver_output(factura), f"{args.output}/factura")
    silver_output(cliente).write.mode("overwrite").parquet(f"{args.output}/cliente")
    cliente.unpersist()
    for df in source_frames:
        df.unpersist()
    source_frames.clear()

    # Silver de tiendas requiere el CSV DIVIPOLA preparado por la ingesta de catálogos.
    completo = bool(args.bronze_database or args.input_completo)
    publicar_tiendas(spark, args, source, counts, quarantine, source_frames, completo)
    if completo:
        publicar_maestros(args, local_source, bronze, quarantine, counts)

    for df in source_frames:
        df.unpersist()
    metrics = dict(counts)
    for label in metrics:
        if not label.endswith(": entrada Bronze"):
            continue
        table = label.split(":")[0]
        rejected = sum(n for label, n in counts if label.startswith(f"{table}: filas en cuarentena ("))
        accounted = (metrics[f"{table}: salida Silver"] + rejected
                     + metrics.get(f"{table}: versiones anteriores o repetidas", 0)
                     + metrics.get(f"{table}: duplicados exactos eliminados dentro de fuente/lote", 0)
                     + metrics.get(f"{table}: versiones descartadas fuera de cuarentena", 0))
        difference = metrics[f"{table}: entrada Bronze"] - accounted
        counts.append((f"{table}: diferencia de conciliación Bronze a Silver", difference))
        if difference:
            raise ValueError(f"{table}: la conciliación Bronze a Silver difiere en {difference} filas")
    if args.bronze_database:
        for label, count in counts:
            logger.info("%s: %s", label, count)
        if args.publication_id:
            publicar(spark, args.output, manifest)
    else:
        guardar_markdown(counts, args.evidencia, args.output)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()


