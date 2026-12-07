"""Contrato de publicación de un directorio Parquet por ejecución de Step Functions."""

import json
import sys


def argumentos_job(parser):
    """Reconoce los argumentos de infraestructura sin ignorar errores en los del job."""
    managed = any(arg.split("=", 1)[0] in {"--JOB_NAME", "--JOB_RUN_ID"} for arg in sys.argv[1:])
    if managed:
        for flag in (
            "JOB_NAME", "JOB_ID", "JOB_RUN_ID", "TempDir", "RedshiftTempDir", "conf",
            "extra-py-files", "extra-jars", "extra-files", "datalake-formats",
            "enable-spark-ui", "spark-event-logs-path", "enable-observability-metrics",
            "enable-metrics", "enable-continuous-cloudwatch-log", "enable-glue-datacatalog",
            "job-bookmark-option", "job-language", "scriptLocation", "job-run-id",
            "enable-job-insights", "enable-auto-scaling", "enable-s3-parquet-optimized-committer",
            "additional-python-modules", "SECURITY_CONFIGURATION", "encryption-type",
            "internal-lib-urls", "glue-di-packages-correlation-ids", "tenant-internal",
        ):
            parser.add_argument("--" + flag, nargs="?", dest="_glue")
    return parser.parse_args()


def escribir_mensual(frame, destino):
    spark = frame.sparkSession
    frame.createOrReplaceTempView("_salida_mensual")
    try:
        rows = spark.sql("SELECT /*+ REBALANCE(anio, mes) */ * FROM _salida_mensual")
        rows.write.mode("overwrite").partitionBy("anio", "mes").parquet(destino)
    finally:
        spark.catalog.dropTempView("_salida_mensual")


def _marker(spark, root):
    path = spark._jvm.org.apache.hadoop.fs.Path(root.rstrip("/") + "/_publicacion.json")
    return path, path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())


def iniciar_publicacion(spark, root, expected):
    """Devuelve False si ya terminó. Glue serializa los escritores de cada capa."""
    path, fs = _marker(spark, root)
    if fs.exists(path):
        existing = _leer_marca(spark, path, fs)
        if not expected or existing["capa"] != expected["capa"]:
            raise ValueError(f"Destino administrado incompatible en {root}")
        if existing["ejecucion"] == expected["ejecucion"]:
            if any(existing.get(k) != v for k, v in expected.items()):
                raise ValueError("El reintento cambió los parámetros de publicación")
            if existing.get("estado", "COMPLETO") == "COMPLETO":
                return False
        elif (expected["snapshot_ms"] <= existing["snapshot_ms"]
              or expected["fecha_corte"] < existing["fecha_corte"]):
            raise ValueError("La capa contiene una publicación posterior")
    if expected:
        _escribir_marca(spark, root, {**expected, "estado": "EN_PROCESO"})
    return True


def publicar(spark, root, manifest):
    _escribir_marca(spark, root, {**manifest, "estado": "COMPLETO"})


def _escribir_marca(spark, root, manifest):
    path, fs = _marker(spark, root)
    stream = fs.create(path, True)
    try:
        stream.write(bytearray(json.dumps(manifest, sort_keys=True).encode("utf-8")))
    finally:
        stream.close()


def leer_publicacion(spark, root, run_id, layer):
    path, fs = _marker(spark, root)
    if not fs.exists(path):
        raise ValueError(f"Falta la marca de publicación de {layer} en {root}")
    manifest = _leer_marca(spark, path, fs)
    if manifest.pop("estado", "COMPLETO") != "COMPLETO":
        raise ValueError(f"La publicación de {layer} está en curso o quedó incompleta")
    if manifest["ejecucion"] != run_id or manifest["capa"] != layer:
        raise ValueError("El manifiesto corresponde a otra ejecución o capa")
    return manifest


def _leer_marca(spark, path, fs):
    stream = fs.open(path)
    try:
        return json.loads(spark._jvm.org.apache.commons.io.IOUtils.toString(stream, "UTF-8"))
    finally:
        stream.close()
