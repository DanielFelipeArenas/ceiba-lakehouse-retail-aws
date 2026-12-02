"""Ingesta parametrizada a Bronze Iceberg (AWS Glue 5.0).

Landing conserva los originales. Bronze conserva campos de negocio como texto,
con metadatos y hash determinista. No deduplica, no borra ni sobrescribe.
"""
import json
import re
import sys
from urllib.parse import urlparse

PARAMS = [
    "JOB_NAME", "bucket", "database", "batch_id", "landing_prefix",
    "bronze_prefix", "config_uri", "aws_region", "modo", "read_mode",
]
LEGACY = ["_batch_id", "_ingested_at", "_source_file"]
CONTROL = ["_origen", "_fuente", "_lote", "_fecha_ingesta", "_hash_registro"]
HASH_TYPES = {"number", "boolean", "date", "timestamp", "time"}


def identifier(value):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", value):
        raise ValueError("Identificador SQL invalido")
    return value


def relative_path(value):
    path = value.strip("/")
    if not path or any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError("Ruta S3 relativa invalida")
    if any(ch in path for ch in (":", "?", "#", "\\")):
        raise ValueError("Ruta S3 relativa invalida")
    return path


def validate_args(args):
    for name in ("database", "batch_id"):
        identifier(args[name])
    if args["modo"] not in ("validar", "prueba", "completo"):
        raise ValueError("modo debe ser validar, prueba o completo")
    if args["read_mode"] not in ("landing", "legacy"):
        raise ValueError("read_mode debe ser landing o legacy")
    landing = relative_path(args["landing_prefix"])
    bronze = relative_path(args["bronze_prefix"])
    if not landing.startswith("landing/") or not bronze.startswith("bronze/"):
        raise ValueError("Usar prefijos separados bajo landing/ y bronze/")
    if args["read_mode"] == "legacy":
        identifier(args["legacy_database"])
        if args["database"] == args["legacy_database"]:
            raise ValueError("La migracion requiere una base destino distinta")


def parse_s3_uri(uri):
    path = urlparse(uri)
    if path.scheme != "s3" or not path.netloc or not path.path.strip("/") or path.query or path.fragment:
        raise ValueError("config_uri debe ser una URI S3 de un objeto")
    return path.netloc, relative_path(path.path)


def read_config(s3, uri):
    bucket, key = parse_s3_uri(uri)
    config = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    if config["version"] != 2:
        raise ValueError("Se requiere ingestion_sources.json version 2")
    return config


def select_tables(config, batch_id, modo, read_mode):
    batch = config["batches"][batch_id]
    if batch["format"] not in ("csv", "jsonl", "parquet"):
        raise ValueError("Formato no soportado")
    if read_mode == "legacy" and batch["source"] != "lotes":
        raise ValueError("Migracion legacy reservada para lotes mensuales")
    if not re.fullmatch(r"[A-Za-z0-9_+/-]+", batch["source_timezone"]):
        raise ValueError("Zona horaria de fuente invalida")
    names = batch["test_tables"] if modo == "prueba" else list(batch["tables"])
    if not names or len(names) != len(set(names)) or not set(names) <= set(batch["tables"]):
        raise ValueError("Configuracion de tablas invalida")
    for name in names:
        identifier(name)
        entry = batch["tables"][name]
        relative_path(entry["path"])
        if "expected_count" in entry and (type(entry["expected_count"]) is not int or entry["expected_count"] < 0):
            raise ValueError(f"Conteo esperado invalido: {name}")
        table = config["tables"][name]
        columns = table["columns"]
        if not columns or len(columns) != len(set(columns)) or set(columns) & set(LEGACY + CONTROL):
            raise ValueError(f"Columnas invalidas: {name}")
        for col in columns:
            identifier(col)
        types = table.get("hash_types", {})
        if not set(types) <= set(columns) or not set(types.values()) <= HASH_TYPES:
            raise ValueError(f"Tipos de hash invalidos: {name}")
    return batch, names


def snake_case(name):
    name = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def normalized_names(names, aliases=None):
    aliases = aliases or {}
    result = [aliases.get(c, aliases.get(snake_case(c), snake_case(c))) for c in names]
    if len(result) != len(set(result)):
        raise ValueError("Colision de columnas al normalizar nombres")
    for col in result:
        identifier(col)
    return result


def normalize_names(df, aliases=None):
    return df.toDF(*normalized_names(df.columns, aliases))


def require_columns(actual, expected, name):
    missing, extra = set(expected) - set(actual), set(actual) - set(expected)
    if missing or extra or len(actual) != len(set(actual)):
        raise RuntimeError(f"Esquema {name}: faltan={sorted(missing)}, sobran={sorted(extra)}")


def source_uri(args, entry):
    suffix = "/" if entry["path"].endswith("/") else ""
    return (f"s3://{args['bucket']}/{relative_path(args['landing_prefix'])}/"
            f"{relative_path(entry['path'])}{suffix}")


def read_landing(spark, uri, fmt, entry):
    from pyspark.sql import functions as F
    if fmt == "parquet":
        df = spark.read.parquet(uri)
    elif fmt == "csv":
        df = (spark.read.option("header", "true").option("inferSchema", "false")
              .option("mode", "FAILFAST").option("enforceSchema", "false").csv(uri))
    elif fmt == "jsonl":
        df = (spark.read.option("multiLine", "false").option("mode", "FAILFAST")
              .option("primitivesAsString", "true").json(uri))
    else:
        raise ValueError(f"Formato no soportado: {fmt}")
    df = normalize_names(df, entry.get("root_aliases"))
    if entry.get("array"):
        array = identifier(entry["array"])
        keys = [identifier(key) for key in entry["parent_keys"]]
        if not set(keys + [array]) <= set(df.columns):
            raise RuntimeError("Faltan llaves o array en el JSONL")
        children = df.select(*keys, F.explode(F.col(array)).alias("_item"))
        df = children.select(*keys, "_item.*")
    elif entry.get("drop_fields"):
        if not set(entry["drop_fields"]) <= set(df.columns):
            raise RuntimeError("Faltan arrays de ventas en el JSONL")
        df = df.drop(*entry["drop_fields"])
    return normalize_names(df, entry.get("aliases"))


def align_business(df, columns, name):
    from pyspark.sql import functions as F
    from pyspark.sql.types import TimestampType
    require_columns(df.columns, columns, name)
    fields = {field.name: field.dataType for field in df.schema.fields}
    return df.select(*[
        F.date_format(F.col(col), "yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'").alias(col)
        if isinstance(fields[col], TimestampType) else F.col(col).cast("string").alias(col)
        for col in columns
    ])


def hash_value(name, kind, source_timezone):
    """Normaliza solo para el hash. Conserva el valor original en Bronze.

    No redondea decimales, no modifica codigos ni reemplaza valores invalidos.
    Los formatos de fecha sin offset usan la zona declarada por la fuente.
    """
    from pyspark.sql import functions as F
    raw = F.col(name)
    value = F.trim(raw)
    if kind == "number":
        unsigned = F.regexp_replace(value, r"^[+-]", "")
        unsigned = F.regexp_replace(unsigned, r"^0+(?=[0-9])", "")
        unsigned = F.regexp_replace(unsigned, r"(\.[0-9]*?)0+$", "$1")
        unsigned = F.regexp_replace(unsigned, r"\.$", "")
        canonical = (F.when(unsigned == "0", F.lit("0"))
                     .when(value.startswith("-"), F.concat(F.lit("-"), unsigned))
                     .otherwise(unsigned))
        return F.when(value.rlike(r"^[+-]?[0-9]+(?:\.[0-9]+)?$"), canonical).otherwise(raw)
    if kind == "boolean":
        lowered = F.lower(value)
        return (F.when(lowered.isin("true", "t", "1"), F.lit("true"))
                .when(lowered.isin("false", "f", "0"), F.lit("false")).otherwise(raw))
    if kind == "date":
        parsed = F.expr(f"try_cast(`{identifier(name)}` AS DATE)")
        return F.when(value.rlike(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$") & parsed.isNotNull(),
                      F.date_format(parsed, "yyyy-MM-dd")).otherwise(raw)
    if kind == "timestamp":
        parsed = F.expr(f"try_cast(`{identifier(name)}` AS TIMESTAMP)")
        offset = value.rlike(r"(?:[zZ]|[+-][0-9]{2}(?::?[0-9]{2})?)$")
        instant = F.when(offset, parsed).otherwise(F.to_utc_timestamp(parsed, source_timezone))
        iso_like = value.rlike(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}")
        return F.when(iso_like & parsed.isNotNull(),
                      F.date_format(instant, "yyyy-MM-dd'T'HH:mm:ss.SSSSSS'Z'")).otherwise(raw)
    # TIME se preserva tal como llega de PostgreSQL; no se aplica zona horaria.
    return raw


def add_control(df, table, batch):
    from pyspark.sql import functions as F
    columns = table["columns"]
    kinds = table.get("hash_types", {})
    payload = F.to_json(F.struct(*[
        hash_value(col, kinds.get(col), batch["source_timezone"]).alias(col)
        for col in columns
    ]), options={"ignoreNullFields": "false"})
    return (df.withColumn("_origen", F.col("_source_file"))
            .withColumn("_fuente", F.lit(batch["source"]))
            .withColumn("_lote", F.col("_batch_id"))
            .withColumn("_fecha_ingesta", F.col("_ingested_at"))
            .withColumn("_hash_registro", F.sha2(payload, 256))
            .select(*(columns + LEGACY + CONTROL)))


def table_location(spark, table):
    rows = spark.sql(f"DESCRIBE TABLE EXTENDED {table}").collect()
    locations = [row.data_type for row in rows if row.col_name.strip() == "Location"]
    if len(locations) != 1:
        raise RuntimeError(f"No se pudo comprobar la ubicacion de {table}")
    return locations[0].rstrip("/") + "/"


def overlaps(first, second):
    first, second = first.rstrip("/") + "/", second.rstrip("/") + "/"
    return first.startswith(second) or second.startswith(first)


def read_batch(spark, args, name, table, batch, entry, uri, destination):
    from pyspark.sql import functions as F
    columns = table["columns"]
    if args["read_mode"] == "legacy":
        old_name = f"glue_catalog.{args['legacy_database']}.{name}"
        if overlaps(table_location(spark, old_name), destination):
            raise RuntimeError("Las ubicaciones origen y destino no pueden solaparse")
        df = spark.table(old_name).filter(F.col("_batch_id") == args["batch_id"])
        require_columns(df.columns, columns + LEGACY, old_name)
        df = df.select(*[F.col(c).cast("string").alias(c) for c in columns], *LEGACY)
    else:
        df = align_business(read_landing(spark, uri, batch["format"], entry), columns, name)
        df = (df.withColumn("_batch_id", F.lit(args["batch_id"]))
              .withColumn("_ingested_at", F.current_timestamp())
              .withColumn("_source_file", F.lit(uri)))
    return add_control(df, table, batch)


def check_metadata(df, args, batch, uri, expected, name):
    from pyspark.sql import functions as F
    valid = df.filter(
        F.col("_batch_id").eqNullSafe(F.lit(args["batch_id"]))
        & F.col("_source_file").eqNullSafe(F.lit(uri))
        & F.col("_origen").eqNullSafe(F.lit(uri))
        & F.col("_fuente").eqNullSafe(F.lit(batch["source"]))
        & F.col("_lote").eqNullSafe(F.lit(args["batch_id"]))
        & F.col("_fecha_ingesta").eqNullSafe(F.col("_ingested_at"))
        & F.col("_fecha_ingesta").isNotNull()
        & F.col("_hash_registro").rlike("^[0-9a-f]{64}$")
    ).count()
    if valid != expected:
        raise RuntimeError(f"Metadatos inconsistentes: {name}, {valid}/{expected}")


def check_same_batch(actual, incoming, columns, expected, args, batch, uri, name):
    if actual.count() != expected:
        raise RuntimeError(f"Carga existente incompleta o duplicada: {name}")
    check_metadata(actual, args, batch, uri, expected, name)
    # Compara multiconjuntos, conservando la multiplicidad de duplicados.
    fields = columns + ["_hash_registro"]
    if actual.select(*fields).exceptAll(incoming.select(*fields)).limit(1).count():
        raise RuntimeError(f"Contenido distinto en lote existente: {name}")


def process_table(spark, s3, logger, args, config, batch, name):
    from pyspark.sql import functions as F
    entry = batch["tables"][name]
    table = config["tables"][name]
    columns = table["columns"]
    uri = source_uri(args, entry)
    destination_key = f"{relative_path(args['bronze_prefix'])}/{name}/"
    destination = f"s3://{args['bucket']}/{destination_key}"
    full_name = f"glue_catalog.{args['database']}.{name}"
    logger.info(f"event=table_started table={name} batch={args['batch_id']}")
    df = read_batch(spark, args, name, table, batch, entry, uri, destination).persist()
    try:
        count = df.count()
        expected = entry.get("expected_count")
        if count == 0 or (expected is not None and count != expected):
            raise RuntimeError(f"Conteo origen {name}: {count}/{expected}")
        check_metadata(df, args, batch, uri, count, name)
        exists = spark.catalog.tableExists(full_name)
        before = 0
        if exists:
            if table_location(spark, full_name) != destination:
                raise RuntimeError(f"Ubicacion destino inesperada: {full_name}")
            current = spark.table(full_name)
            if dict(current.dtypes) != dict(df.dtypes):
                raise RuntimeError(f"Esquema incompatible: {full_name}; no se escribio")
            old_batch = current.filter(F.col("_batch_id") == args["batch_id"])
            if old_batch.limit(1).count():
                check_same_batch(old_batch, df, columns, count, args, batch, uri, name)
                logger.info(f"event=table_skipped table={name} rows={count} reason=validated_existing_batch")
                return count
            before = current.count()
            if args["modo"] != "validar":
                df.select(*current.columns).writeTo(full_name).append()
        else:
            # No crear una tabla encima de archivos preexistentes o huerfanos.
            if s3.list_objects_v2(Bucket=args["bucket"], Prefix=destination_key, MaxKeys=1).get("KeyCount", 0):
                raise RuntimeError(f"Destino no vacio sin tabla registrada: {destination}")
            if args["modo"] != "validar":
                (df.writeTo(full_name).using("iceberg")
                 .tableProperty("format-version", "2")
                 .tableProperty("write.format.default", "parquet")
                 .tableProperty("location", destination)
                 .partitionedBy("_fuente", "_lote").create())
        if args["modo"] == "validar":
            logger.info(f"event=table_validated table={name} rows={count} write=false")
            return count
        spark.catalog.refreshTable(full_name)
        result = spark.table(full_name)
        saved = result.filter(F.col("_batch_id") == args["batch_id"])
        if saved.count() != count or result.count() != before + count:
            raise RuntimeError(f"Conteo final incorrecto: {name}")
        check_metadata(saved, args, batch, uri, count, name)
        logger.info(f"event=table_committed table={name} rows={count} previous_rows={before} total_rows={before + count}")
        return count
    finally:
        df.unpersist()


def main():
    import boto3
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark.context import SparkContext

    args = getResolvedOptions(sys.argv, PARAMS)
    if args["read_mode"] == "legacy":
        args.update(getResolvedOptions(sys.argv, ["legacy_database"]))
    validate_args(args)
    ctx = GlueContext(SparkContext.getOrCreate())
    spark = ctx.spark_session
    logger = ctx.get_logger()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    options = {
        "spark.sql.catalog.glue_catalog": "org.apache.iceberg.spark.SparkCatalog",
        "spark.sql.catalog.glue_catalog.warehouse": f"s3://{args['bucket']}/{relative_path(args['bronze_prefix'])}/",
        "spark.sql.catalog.glue_catalog.catalog-impl": "org.apache.iceberg.aws.glue.GlueCatalog",
        "spark.sql.catalog.glue_catalog.io-impl": "org.apache.iceberg.aws.s3.S3FileIO",
    }
    for key, value in options.items():
        spark.conf.set(key, value)
    job = Job(ctx)
    job.init(args["JOB_NAME"], args)
    try:
        s3 = boto3.client("s3", region_name=args["aws_region"])
        config = read_config(s3, args["config_uri"])
        batch, names = select_tables(config, args["batch_id"], args["modo"], args["read_mode"])
        logger.info(f"event=bronze_started batch={args['batch_id']} mode={args['modo']} tables={len(names)}")
        total = sum(process_table(spark, s3, logger, args, config, batch, name) for name in names)
        job.commit()
        logger.info(f"event=bronze_completed batch={args['batch_id']} tables={len(names)} rows={total}")
    except Exception as exc:
        logger.error(f"event=bronze_failed batch={args['batch_id']} error_type={type(exc).__name__}")
        raise


if __name__ == "__main__":
    main()
