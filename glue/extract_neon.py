"""Extract the historical PostgreSQL snapshot into S3 Landing (Glue 5.0)."""
import json
import re
import sys
from urllib.parse import urlparse

PARAMS = [
    "JOB_NAME", "bucket", "landing_prefix", "config_uri", "batch_id",
    "source_schema", "secret_name", "aws_region", "modo",
]


def identifier(value):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", value):
        raise ValueError("Identificador SQL invalido")
    return value


def landing_prefix(value):
    prefix = value.strip("/")
    if not prefix.startswith("landing/") or any(
        part in ("", ".", "..") for part in prefix.split("/")
    ):
        raise ValueError("landing_prefix debe estar bajo landing/")
    return prefix + "/"


def parse_s3_uri(uri):
    path = urlparse(uri)
    if path.scheme != "s3" or not path.netloc or not path.path.strip("/") or path.query or path.fragment:
        raise ValueError("config_uri debe ser una URI S3 de un objeto")
    return path.netloc, path.path.lstrip("/")


def read_config(s3, uri):
    bucket, key = parse_s3_uri(uri)
    return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())


def select_tables(batch, modo):
    if modo not in ("prueba", "completo", "validar"):
        raise ValueError("modo debe ser prueba, completo o validar")
    if batch["format"] != "parquet" or batch["source"] != "neon":
        raise ValueError("La extraccion requiere un lote historico Neon")
    names = batch["extract_test_tables"] if modo == "prueba" else list(batch["tables"])
    if not names or len(set(names)) != len(names) or not set(names) <= set(batch["tables"]):
        raise ValueError("Configuracion de tablas invalida")
    return names


def source_sql(schema, name, columns):
    schema, name = identifier(schema), identifier(name)
    expressions = []
    for col in columns:
        col = identifier(col)
        # PostgreSQL TIME is kept as text to preserve the wall-clock value.
        expressions.append(
            f"{col}::text AS {col}"
            if name == "horario_tienda" and col in ("hora_apertura", "hora_cierre")
            else col
        )
    return f"(SELECT {', '.join(expressions)} FROM {schema}.{name}) AS src"


def completed(s3, bucket, prefix):
    from botocore.exceptions import ClientError
    try:
        s3.head_object(Bucket=bucket, Key=prefix + "_SUCCESS")
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def validate_copy(spark, destination, expected, columns):
    saved = spark.read.parquet(destination)
    count = saved.count()
    if count != expected or saved.columns != columns:
        raise RuntimeError(f"Copia Landing inconsistente: {destination}, {count}/{expected}")
    return count


def main():
    import boto3
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark.context import SparkContext

    args = getResolvedOptions(sys.argv, PARAMS)
    bucket = args["bucket"]
    prefix = landing_prefix(args["landing_prefix"])
    schema = identifier(args["source_schema"])
    region = args["aws_region"]
    s3 = boto3.client("s3", region_name=region)
    config = read_config(s3, args["config_uri"])
    batch = config["batches"][args["batch_id"]]
    names = select_tables(batch, args["modo"])

    ctx = GlueContext(SparkContext.getOrCreate())
    spark = ctx.spark_session
    logger = ctx.get_logger()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.sparkContext._jsc.hadoopConfiguration().set(
        "mapreduce.fileoutputcommitter.marksuccessfuljobs", "true"
    )
    job = Job(ctx)
    job.init(args["JOB_NAME"], args)
    logger.info(f"event=extraction_started batch={args['batch_id']} mode={args['modo']} tables={len(names)}")

    try:
        # Fetch credentials only if a new extraction is actually required.
        secret = None
        jdbc_url = None
        total = 0
        for name in names:
            identifier(name)
            entry = batch["tables"][name]
            expected = entry["expected_count"]
            columns = config["tables"][name]["columns"]
            if entry["path"].strip("/") != name:
                raise ValueError(f"Ruta historica invalida para {name}")
            key = prefix + name + "/"
            destination = f"s3://{bucket}/{key}"
            if completed(s3, bucket, key):
                count = validate_copy(spark, destination, expected, columns)
                logger.info(f"event=table_skipped table={name} rows={count} reason=validated_existing_copy")
                total += count
                continue
            if s3.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1).get("KeyCount", 0):
                raise RuntimeError(f"Copia sin marcador _SUCCESS: {destination}; revisar sin borrar")
            if args["modo"] == "validar":
                raise RuntimeError(f"Falta copia completa: {destination}")
            if secret is None:
                secret = json.loads(boto3.client("secretsmanager", region_name=region)
                    .get_secret_value(SecretId=args["secret_name"])["SecretString"])
                host, port, db = secret["host"], secret.get("port", "5432"), secret["dbname"]
                jdbc_url = f"jdbc:postgresql://{host}:{port}/{db}?sslmode=require"
            df = (spark.read.format("jdbc")
                  .option("url", jdbc_url)
                  .option("dbtable", source_sql(schema, name, columns))
                  .option("user", secret["username"])
                  .option("password", secret["password"])
                  .option("driver", "org.postgresql.Driver")
                  .option("fetchsize", "10000").load().persist())
            try:
                count = df.count()
                if count != expected or df.columns != columns:
                    raise RuntimeError(f"Conteo o esquema incorrecto: {name}, {count}/{expected}")
                df.write.mode("errorifexists").parquet(destination)
                if not completed(s3, bucket, key):
                    raise RuntimeError(f"No se encontro _SUCCESS: {destination}")
                total += validate_copy(spark, destination, expected, columns)
                logger.info(f"event=table_extracted table={name} rows={count}")
            finally:
                df.unpersist()
        job.commit()
        logger.info(f"event=extraction_completed batch={args['batch_id']} tables={len(names)} rows={total}")
    except Exception as exc:
        logger.error(f"event=extraction_failed batch={args['batch_id']} error_type={type(exc).__name__}")
        raise


if __name__ == "__main__":
    main()
