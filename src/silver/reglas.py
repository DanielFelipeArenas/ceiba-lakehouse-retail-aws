"""Initial transformations for the four Silver v0 source tables."""

import hashlib
import hmac

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, TimestampType


def _hmac_sha256_udf(hash_key: str):
    key = hash_key.encode("utf-8")
    if len(key) < 32:
        raise ValueError("CLIENTE_HASH_HMAC_KEY debe tener al menos 32 bytes")

    @F.udf(returnType=StringType())
    def hash_value(document_type, normalized_document):
        if not document_type or not normalized_document:
            return None
        message = f"{document_type}|{normalized_document}".encode("utf-8")
        return hmac.new(key, message, hashlib.sha256).hexdigest()

    return hash_value


def _cast_if_present(df: DataFrame, column: str, data_type: str) -> DataFrame:
    if column in df.columns:
        raw_column = f"_raw_{column}"
        if raw_column not in df.columns:
            df = df.withColumn(raw_column, F.col(column).cast("string"))
        df = df.withColumn(
            f"_conversion_fallida_{column}",
            F.col(raw_column).isNotNull()
            & (F.trim(F.col(raw_column)) != "")
            & F.col(column).cast(data_type).isNull(),
        )
        return df.withColumn(column, F.col(column).cast(data_type))
    return df


def _parse_timestamp(
    df: DataFrame, column: str, naive_timezone: str | None = None
) -> DataFrame:
    if column not in df.columns:
        return df
    # A Spark TimestampType already represents an instant; converting it again
    # with a Bronze wall-clock zone would shift it twice.
    if isinstance(df.schema[column].dataType, TimestampType):
        raw_column = f"_raw_{column}"
        if raw_column not in df.columns:
            df = df.withColumn(raw_column, F.col(column).cast("string"))
        return df.withColumn(f"_conversion_fallida_{column}", F.lit(False))
    raw = F.col(column).cast("string")
    raw_column = f"_raw_{column}"
    if raw_column not in df.columns:
        df = df.withColumn(raw_column, raw)
    # Spark acepta offsets ±HH, ±HH:MM y las seis cifras que conserva Aura.
    # La sesión está en UTC; solo las cadenas sin offset requieren zona de origen.
    parsed_with_offset = F.try_to_timestamp(F.trim(raw))
    parsed_without_offset = parsed_with_offset
    has_offset = raw.rlike(r"(?i)(Z|[+-]\d{2}(?::?\d{2})?)$")
    if naive_timezone:
        parsed = F.when(has_offset, parsed_with_offset).otherwise(
            F.to_utc_timestamp(parsed_without_offset, naive_timezone)
        )
    else:
        parsed = F.when(has_offset, parsed_with_offset)
    df = df.withColumn(
        f"_conversion_fallida_{column}",
        F.col(raw_column).isNotNull()
        & (F.trim(F.col(raw_column)) != "")
        & parsed.isNull(),
    )
    return df.withColumn(column, parsed)


def _normalizar_texto(df: DataFrame, columns: list[str]) -> DataFrame:
    for column in columns:
        if column in df.columns:
            df = df.withColumn(column, F.upper(F.trim(F.col(column).cast("string"))))
    return df


def tipar_factura(
    df: DataFrame, hash_key: str, timezone_naive: str | None = None
) -> DataFrame:
    for column, data_type in {
        "numero": "long",
        "num_caja": "smallint",
        "subtotal": "decimal(14,2)",
        "descuento": "decimal(14,2)",
        "iva": "decimal(14,2)",
        "total": "decimal(14,2)",
    }.items():
        df = _cast_if_present(df, column, data_type)
    for column in ("fecha_hora", "updated_at", "_fecha_ingesta"):
        zone = "UTC" if column == "_fecha_ingesta" else timezone_naive
        df = _parse_timestamp(df, column, zone)
    df = _normalizar_texto(
        df, ["cod_tienda", "prefijo", "estado", "cod_canal", "cliente_tipo_doc"]
    )
    if "cliente_num_doc" in df.columns:
        df = df.withColumn(
            "_cliente_num_doc_normalizado",
            F.upper(F.regexp_replace(F.trim(F.col("cliente_num_doc")), r"[ .]", "")),
        )
        has_identity = F.col("cliente_tipo_doc").isNotNull() & F.col(
            "_cliente_num_doc_normalizado"
        ).isNotNull()
        df = df.withColumn(
            "cliente_hash",
            F.when(
                has_identity
                & (F.length(F.col("_cliente_num_doc_normalizado")) > 0),
                _hmac_sha256_udf(hash_key)(
                    F.col("cliente_tipo_doc"),
                    F.col("_cliente_num_doc_normalizado"),
                ),
            ),
        ).drop("cliente_num_doc", "_cliente_num_doc_normalizado")
    if "fecha_hora" in df.columns:
        fecha_colombia = F.from_utc_timestamp(F.col("fecha_hora"), "America/Bogota")
        df = (
            df.withColumn("fecha", F.to_date(fecha_colombia))
            .withColumn("hora", F.hour(fecha_colombia).cast("smallint"))
            .withColumn("anio", F.year(fecha_colombia).cast("smallint"))
            .withColumn("mes", F.month(fecha_colombia).cast("smallint"))
        )
    if {"cod_tienda", "prefijo", "numero"}.issubset(df.columns):
        df = df.withColumn(
            "factura_id",
            F.concat_ws("|", "cod_tienda", "prefijo", F.col("numero").cast("string")),
        )
    return df


def marcar_anuladas(df: DataFrame, estados_anulados: list[str]) -> DataFrame:
    if "estado" not in df.columns:
        raise ValueError("factura no tiene la columna estado; no se puede clasificar anuladas")
    states = [s.strip().upper() for s in estados_anulados if s.strip()]
    if not states:
        raise ValueError("Indique --estados-anulados luego de revisar los valores de estado")
    return df.withColumn("es_anulada", F.coalesce(F.col("estado").isin(states), F.lit(False)))


def tipar_detalle(df: DataFrame) -> DataFrame:
    for column, data_type in {
        "numero": "long",
        "linea": "smallint",
        "cantidad": "decimal(10,3)",
        "precio_unitario": "decimal(12,2)",
        "descuento_linea": "decimal(12,2)",
        "iva_linea": "decimal(12,2)",
        "total_linea": "decimal(14,2)",
    }.items():
        df = _cast_if_present(df, column, data_type)
    if "descuento_linea" in df.columns:
        df = df.withColumn(
            "descuento_linea",
            F.coalesce(F.col("descuento_linea"), F.lit(0).cast("decimal(12,2)")),
        )
    return _normalizar_texto(df, ["cod_tienda", "prefijo", "sku"])


def tipar_pago(df: DataFrame) -> DataFrame:
    for column, data_type in {
        "numero": "long",
        "secuencia": "smallint",
        "valor": "decimal(14,2)",
        "cuotas": "smallint",
    }.items():
        df = _cast_if_present(df, column, data_type)
    df = _normalizar_texto(df, ["cod_tienda", "prefijo", "cod_medio_pago"])
    return df.drop("num_autorizacion") if "num_autorizacion" in df.columns else df


def _normalizar_municipio(df: DataFrame) -> DataFrame:
    columna = "cod_municipio_dane"
    codigo = F.regexp_replace(F.trim(F.col(columna).cast("string")), r"\.0$", "")
    return df.withColumn(columna, F.when(codigo.rlike(r"^[0-9]{4,5}$"), F.lpad(codigo, 5, "0")))


def normalizar_divipola(df: DataFrame) -> DataFrame:
    aliases = {
        "cod_municipio_dane": (
            "cod_municipio_dane", "Código Municipio", "Codigo Municipio", "codigo_municipio"
        ),
        "municipio": ("municipio", "Nombre Municipio", "nombre_municipio"),
        "departamento": ("departamento", "Nombre Departamento", "nombre_departamento"),
        "region": ("region", "Región", "Region"),
    }
    for target, choices in aliases.items():
        source = next((name for name in choices if name in df.columns), None)
        if source is None:
            raise ValueError(f"El catálogo DIVIPOLA no tiene columna para {target}: {choices}")
        if source != target:
            df = df.withColumnRenamed(source, target)

    return _normalizar_municipio(df).select("cod_municipio_dane", "municipio", "departamento", "region")


def seleccionar_tienda_vigente(df: DataFrame, zona: str | None):
    df = _normalizar_texto(df, ["cod_tienda"])
    df = _parse_timestamp(df, "updated_at", zona)
    df, invalidas = separar_filas_invalidas(df, ["cod_tienda"], ["updated_at"])
    vigentes, descartadas, _, ambiguas = deduplicar_versiones(df, ["cod_tienda"])
    return vigentes, descartadas, invalidas, ambiguas


def normalizar_tienda(
    tienda: DataFrame,
    divipola: DataFrame,
    zona: DataFrame,
    caja: DataFrame,
    timezone_naive: str | None = None,
) -> DataFrame:
    for column, data_type in {
        "area_venta_m2": "decimal(8,2)",
        "latitud": "decimal(9,6)",
        "longitud": "decimal(9,6)",
    }.items():
        tienda = _cast_if_present(tienda, column, data_type)
    for column in ("fecha_apertura", "fecha_cierre", "updated_at", "_fecha_ingesta"):
        if column in tienda.columns:
            if column == "updated_at" or column == "_fecha_ingesta":
                zone = "UTC" if column == "_fecha_ingesta" else timezone_naive
                tienda = _parse_timestamp(tienda, column, zone)
            else:
                tienda = _cast_if_present(tienda, column, "date")

    tienda = _normalizar_texto(tienda, ["cod_tienda", "cod_zona", "estado", "formato"])
    tienda = _normalizar_municipio(tienda)

    geografica = normalizar_divipola(divipola).alias("geo")
    zonas = zona.select(
        F.upper(F.trim(F.col("cod_zona"))).alias("_cod_zona"),
        F.col("nombre").alias("zona"),
        F.col("gerente_zona"),
    ).alias("z")
    cajas = (
        caja.groupBy(F.upper(F.trim(F.col("cod_tienda"))).alias("_cod_tienda"))
        .agg(F.count(F.lit(1)).cast("smallint").alias("num_cajas"))
        .alias("c")
    )
    enriched = (
        tienda.alias("t")
        .join(geografica, "cod_municipio_dane", "left")
        .join(zonas, F.col("t.cod_zona") == F.col("z._cod_zona"), "left")
        .join(cajas, F.col("t.cod_tienda") == F.col("c._cod_tienda"), "left")
        .drop("_cod_zona", "_cod_tienda")
        .withColumn("num_cajas", F.coalesce(F.col("num_cajas"), F.lit(0).cast("smallint")))
    )
    allowed = [
        "cod_tienda", "nombre", "formato", "estado", "fecha_apertura", "fecha_cierre",
        "area_venta_m2", "num_cajas", "cod_zona", "zona", "gerente_zona",
        "cod_municipio_dane", "municipio", "departamento", "region", "latitud", "longitud",
    ]
    missing = [column for column in allowed if column not in enriched.columns]
    if missing:
        raise ValueError(f"La tienda enriquecida no tiene columnas esperadas: {missing}")
    return enriched.select(*allowed)


def auditar_nulos_y_conversiones(
    df: DataFrame, tabla: str, columns: list[str], registro: list[tuple[str, int]]
) -> None:
    expressions = []
    metric_names = []
    for column in columns:
        if column not in df.columns:
            continue
        raw_column = f"_raw_{column}" if f"_raw_{column}" in df.columns else column
        raw = F.trim(F.col(raw_column).cast("string"))
        output = F.col(column)
        expressions.extend(
            [
                F.sum(F.when(raw.isNull() | (raw == ""), 1).otherwise(0)),
                F.sum(F.when(output.isNull(), 1).otherwise(0)),
            ]
        )
        metric_names.extend(
            [
                f"{tabla}: {column} nulos/vacíos antes del tipado",
                f"{tabla}: {column} nulos después del tipado",
            ]
        )
        failure_column = f"_conversion_fallida_{column}"
        if failure_column in df.columns:
            expressions.append(
                F.sum(F.when(F.col(failure_column), 1).otherwise(0))
            )
            metric_names.append(f"{tabla}: {column} conversiones fallidas")

    if expressions:
        values = df.agg(*expressions).first()
        registro.extend((name, int(value or 0)) for name, value in zip(metric_names, values))


def separar_filas_invalidas(
    df: DataFrame, required_columns: list[str], cast_columns: list[str]
) -> tuple[DataFrame, DataFrame]:
    invalid_conditions = []
    reasons = []
    for column in required_columns:
        if column not in df.columns:
            continue
        raw = F.trim(F.col(column).cast("string"))
        bad = F.col(column).isNull() | (raw == "")
        invalid_conditions.append(bad)
        reasons.append(F.when(bad, F.lit(f"missing:{column}")))
    for column in cast_columns:
        failure_name = f"_conversion_fallida_{column}"
        if column not in df.columns or failure_name not in df.columns:
            continue
        bad = F.col(failure_name)
        invalid_conditions.append(bad)
        reasons.append(F.when(bad, F.lit(f"invalid:{column}")))
    if not invalid_conditions:
        return df, df.limit(0).withColumn("_cuarentena_motivo", F.lit(None).cast("string"))
    condition = invalid_conditions[0]
    for extra in invalid_conditions[1:]:
        condition = condition | extra
    reason = F.concat_ws(";", *reasons)
    invalid = df.filter(condition).withColumn("_cuarentena_motivo", reason)
    valid = df.filter(~condition)
    return valid, invalid


def normalizar_cliente(
    df: DataFrame,
    hash_key: str,
    fecha_referencia: str | None = None,
    timezone_naive: str | None = None,
    retirar_pii: bool = True,
) -> DataFrame:
    if "cod_municipio_dane" in df.columns:
        df = _normalizar_municipio(df)
    for column in ("fecha_nacimiento", "fecha_registro", "updated_at", "_fecha_ingesta"):
        if column in df.columns and column in ("updated_at", "_fecha_ingesta"):
            zone = "UTC" if column == "_fecha_ingesta" else timezone_naive
            df = _parse_timestamp(df, column, zone)
        elif column in df.columns:
            df = _cast_if_present(df, column, "date")

    if "tipo_documento" in df.columns:
        df = df.withColumn("tipo_documento", F.upper(F.trim(F.col("tipo_documento"))))
    if "numero_documento" in df.columns:
        df = df.withColumn(
            "numero_documento_normalizado",
            F.upper(F.regexp_replace(F.trim(F.col("numero_documento")), r"[ .]", "")),
        )
    if {"tipo_documento", "numero_documento_normalizado"}.issubset(df.columns):
        valid_doc = F.col("tipo_documento").isNotNull() & F.col(
            "numero_documento_normalizado"
        ).isNotNull() & (F.length(F.col("numero_documento_normalizado")) > 0)
        df = df.withColumn(
            "cliente_hash",
            F.when(
                valid_doc,
                _hmac_sha256_udf(hash_key)(
                    F.col("tipo_documento"),
                    F.col("numero_documento_normalizado"),
                ),
            ),
        )

    if "razon_social" in df.columns:
        legal_name = F.length(F.trim(F.col("razon_social"))) > 0
        df = df.withColumn(
            "tipo_persona",
            F.when(legal_name, F.lit("JURIDICA")).otherwise(F.lit("NO_DETERMINADA")),
        )
    elif "tipo_persona" not in df.columns:
        df = df.withColumn("tipo_persona", F.lit("NO_DETERMINADA"))

    if "fecha_nacimiento" in df.columns:
        if fecha_referencia:
            edad = F.floor(
                F.months_between(F.to_date(F.lit(fecha_referencia)), F.col("fecha_nacimiento"))
                / 12
            )
            df = df.withColumn(
                "rango_edad",
                F.when(F.col("fecha_nacimiento").isNull(), F.lit(None).cast("string"))
                .when(edad < 18, "0-17")
                .when(edad < 30, "18-29")
                .when(edad < 45, "30-44")
                .when(edad < 60, "45-59")
                .otherwise("60+"),
            )
        else:
            # La fecha de corte debe ser un parámetro estable de la corrida.
            df = df.withColumn("rango_edad", F.lit(None).cast("string"))

    return retirar_pii_cliente(df) if retirar_pii else df


def retirar_pii_cliente(df: DataFrame) -> DataFrame:
    pii_columns = [
        "numero_documento", "numero_documento_normalizado", "nombres", "apellidos",
        "razon_social", "email", "celular", "fecha_nacimiento",
    ]
    temporary = [
        c for c in df.columns
        if c.startswith("_raw_") or c.startswith("_conversion_fallida_")
    ]
    return df.drop(*[c for c in pii_columns + temporary if c in df.columns])


def deduplicar_exactas(df: DataFrame) -> tuple[DataFrame, int]:
    if "_hash_registro" not in df.columns:
        raise ValueError("Falta _hash_registro; simule Bronze antes de ejecutar Silver")
    # Persistir la ventana evita recalcularla para los conteos y la salida.
    df = df.persist()
    before = df.count()
    exact_key = [
        column
        for column in ("_origen", "_fuente", "_lote", "_hash_registro")
        if column in df.columns
    ]
    if not exact_key:
        raise ValueError("No hay columnas de procedencia para deduplicar filas exactas")
    order = (
        [F.col("_fecha_ingesta").asc_nulls_last()]
        if "_fecha_ingesta" in df.columns
        else [F.col("_hash_registro").asc()]
    )
    window = Window.partitionBy(*exact_key).orderBy(*order)
    result = (
        df.withColumn("_rn_exact", F.row_number().over(window))
        .filter(F.col("_rn_exact") == 1)
        .drop("_rn_exact")
    ).persist()
    after = result.count()
    df.unpersist()
    return result, before - after


def deduplicar_versiones(
    df: DataFrame, keys: list[str], version_column: str = "updated_at"
) -> tuple[DataFrame, int, int, DataFrame]:
    missing = [c for c in keys if c not in df.columns]
    if missing:
        raise ValueError(f"Faltan columnas de llave para deduplicar: {missing}")

    tie_columns = [c for c in (version_column, "_lote", "_fecha_ingesta") if c in df.columns]
    if not tie_columns:
        raise ValueError("No hay columnas de versión ni control para ordenar las filas")

    order = [F.col(c).desc_nulls_last() for c in tie_columns]
    window = Window.partitionBy(*keys).orderBy(*order)
    ranked = (
        df.withColumn("_rank_version", F.rank().over(window))
        .withColumn("_rn_version", F.row_number().over(window))
    ).persist()
    ambiguous_keys = (
        ranked.filter(F.col("_rank_version") == 1)
        .groupBy(*keys)
        .agg(F.countDistinct("_hash_registro").alias("_versiones"))
        .filter(F.col("_versiones") > 1)
        .select(*keys)
        .persist()
    )
    before = df.count()
    ambiguous_rows = df.join(ambiguous_keys, keys, "inner").persist()
    result = (
        ranked.filter(F.col("_rn_version") == 1)
        .join(ambiguous_keys, keys, "left_anti")
        .drop("_rank_version", "_rn_version")
    ).persist()
    ambiguous_count = ambiguous_keys.count()
    quarantined_rows = ambiguous_rows.count()
    result_count = result.count()
    discarded = before - result_count - quarantined_rows
    ranked.unpersist()
    ambiguous_keys.unpersist()
    df.unpersist()
    return result, discarded, ambiguous_count, ambiguous_rows
