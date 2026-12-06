"""Initial transformations for the four Silver v0 source tables."""

import hmac
from datetime import date

from pyspark.sql import DataFrame, Observation, Window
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
        return hmac.digest(key, message, "sha256").hex()

    return hash_value


def _cast_if_present(df: DataFrame, column: str, data_type: str) -> DataFrame:
    if column in df.columns:
        raw_column = f"_raw_{column}"
        if raw_column not in df.columns:
            df = df.withColumn(raw_column, F.col(column).cast("string"))
        converted = F.expr(f"try_cast(`{column}` as {data_type})")
        df = df.withColumn(
            f"_conversion_fallida_{column}",
            F.col(raw_column).isNotNull()
            & (F.trim(F.col(raw_column)) != "")
            & converted.isNull(),
        )
        return df.withColumn(column, converted)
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
    has_offset = F.trim(raw).rlike(r"(?i)[T ]\d{2}.*(?:Z|[+-]\d{2}(?::?\d{2})?)$")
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
    return df.withColumns({c: F.upper(F.trim(F.col(c).cast("string"))) for c in columns if c in df.columns})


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
        has_type = F.coalesce(F.length("cliente_tipo_doc") > 0, F.lit(False))
        has_number = F.coalesce(F.length("_cliente_num_doc_normalizado") > 0, F.lit(False))
        supplied_number = F.coalesce(F.length(F.trim("cliente_num_doc")) > 0, F.lit(False))
        df = df.withColumn("_identidad_incompleta", (has_type | supplied_number) & ~(has_type & has_number))
        df = df.withColumn(
            "cliente_hash",
            F.when(
                has_type & has_number,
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


def marcar_anuladas(df: DataFrame, estados_anulados: list[str], estados_vigentes=("E",)) -> DataFrame:
    if "estado" not in df.columns:
        raise ValueError("factura no tiene la columna estado; no se puede clasificar anuladas")
    states = [s.strip().upper() for s in estados_anulados if s.strip()]
    if not states:
        raise ValueError("Indique --estados-anulados luego de revisar los valores de estado")
    active = {s.strip().upper() for s in estados_vigentes if s.strip()}
    if not active or active.intersection(states):
        raise ValueError("Los estados vigentes deben existir y ser distintos de los anulados")
    return df.withColumn("es_anulada", F.when(F.col("estado").isin(states), True)
                         .when(F.col("estado").isin(sorted(active)), False))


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
    *,
    catalogo_normalizado: bool = False,
    incluir_diagnostico: bool = False,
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

    geografica = (divipola if catalogo_normalizado else normalizar_divipola(divipola)).alias("geo")
    zonas = zona.select(
        F.upper(F.trim(F.col("cod_zona"))).alias("_cod_zona"),
        F.col("nombre").alias("zona"),
        F.col("gerente_zona"),
    ).distinct().alias("z")
    if not zonas.groupBy("_cod_zona").count().filter("count > 1").isEmpty():
        raise ValueError("Un código normalizado de zona tiene varios nombres o gerentes")
    cajas = (
        caja.groupBy(F.upper(F.trim(F.col("cod_tienda"))).alias("_cod_tienda"))
        .agg(F.countDistinct("num_caja").cast("smallint").alias("num_cajas"))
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
    if not incluir_diagnostico:
        return enriched.select(*allowed)
    checked = ["area_venta_m2", "latitud", "longitud", "fecha_apertura", "fecha_cierre"]
    failures = [F.when(F.col(f"_conversion_fallida_{c}"), F.lit(c)) for c in checked]
    return enriched.select(*allowed, F.concat_ws(",", *failures).alias("_campos_invalidos"))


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

    values = df.agg(F.count("*").alias("filas"), *expressions).first()
    if values.filas == 0:
        raise ValueError(f"La fuente requerida está vacía: {tabla}")
    registro.append((f"{tabla}: entrada Bronze", values.filas))
    registro.extend((name, int(value or 0)) for name, value in zip(metric_names, values[1:]))


def separar_filas_invalidas(
    df: DataFrame, required_columns: list[str], cast_columns: list[str]
) -> tuple[DataFrame, DataFrame]:
    invalid_conditions = []
    reasons = []
    missing = set(required_columns).difference(df.columns)
    if missing:
        raise ValueError(f"Faltan campos obligatorios para validar: {sorted(missing)}")
    for column in required_columns:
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
                F.months_between(F.lit(date.fromisoformat(fecha_referencia)), F.col("fecha_nacimiento"))
                / 12
            )
            df = df.withColumn(
                "rango_edad",
                F.when(F.col("fecha_nacimiento").isNull() | (edad < 0), F.lit(None).cast("string"))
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
    allowed = {"tipo_documento", "cliente_hash", "tipo_persona", "genero", "rango_edad",
               "cod_municipio_dane", "autoriza_datos", "fecha_registro", "updated_at",
               "_origen", "_fuente", "_lote", "_fecha_ingesta", "_hash_registro", "_cuarentena_motivo"}
    return df.select(*[c for c in df.columns if c in allowed])


def _control_invalido(columns):
    bad = ~F.coalesce(F.col("_hash_registro").rlike("^[0-9a-f]{64}$"), F.lit(False))
    for c in ("_origen", "_fuente", "_lote", "_fecha_ingesta"):
        if c in columns:
            bad |= F.col(c).isNull() | (F.trim(F.col(c).cast("string")) == "")
    return bad


def deduplicar_exactas(df: DataFrame) -> tuple[DataFrame, int]:
    if "_hash_registro" not in df.columns:
        raise ValueError("Falta _hash_registro; simule Bronze antes de ejecutar Silver")
    exact_key = [
        column
        for column in ("_origen", "_fuente", "_lote", "_hash_registro")
        if column in df.columns
    ]
    timestamp = F.col("_fecha_ingesta") if "_fecha_ingesta" in df.columns else F.lit(0)
    # La menor fecha no nula gana. La propia fila desempata representaciones
    # canónicamente equivalentes con igual fecha, sin depender del orden físico.
    representative = F.struct(timestamp.isNull().alias("sin_fecha"), timestamp.alias("fecha"),
                              F.struct("*").alias("fila"))
    groups = df.groupBy(*exact_key).agg(F.count("*").alias("n"), F.min(representative).alias("ganadora"),
                                        F.max(_control_invalido(df.columns).cast("int")).alias("invalido"))
    metrics = Observation()
    result = (groups.observe(metrics, F.sum(F.col("n") - 1).alias("descartadas"),
                             F.count_if(F.col("invalido") == 1).alias("invalidos"))
              .select("ganadora.fila.*").persist())
    result.count()
    stats = metrics.get
    if stats["invalidos"]:
        result.unpersist()
        raise ValueError("Metadatos Bronze ausentes o inválidos antes de publicar la deduplicación")
    return result, stats["descartadas"] or 0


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
    group = Window.partitionBy(*keys)
    top_hash = F.when(F.col("_rank_version") == 1, F.col("_hash_registro"))
    invalid_key = F.lit(False)
    for key in keys:
        invalid_key |= F.col(key).isNull() | (F.trim(F.col(key).cast("string")) == "")
    invalid_control = _control_invalido(df.columns)
    provenance = [F.col(c).asc_nulls_last() for c in ("_origen", "_fuente") if c in df.columns]
    representative = Window.partitionBy(*keys).orderBy(*order, *provenance)
    ranked = (
        df.withColumn("_rank_version", F.rank().over(window))
        .withColumn("_rn_version", F.row_number().over(representative))
        .withColumn("_cuarentena_motivo",
                    F.when(invalid_key, "invalid_version_key")
                    .when(F.max(invalid_control.cast("int")).over(group) > 0, "invalid_bronze_control")
                    .when(F.min(top_hash).over(group) != F.max(top_hash).over(group), "ambiguous_versions"))
    ).persist()
    rejected = F.col("_cuarentena_motivo").isNotNull()
    first = F.col("_rn_version") == 1
    stats = ranked.agg(F.count_if(rejected & first).alias("groups"),
                       F.count_if(~rejected & ~first).alias("discarded")).first()
    ambiguous_rows = ranked.filter(rejected).drop("_rank_version", "_rn_version").persist()
    result = (
        ranked.filter(first & ~rejected)
        .drop("_rank_version", "_rn_version", "_cuarentena_motivo")
    ).persist()
    # Materializar ambas ramas antes de liberar la clasificación compartida.
    if stats.groups:
        ambiguous_rows.count()
    else:
        ambiguous_rows.unpersist()
        ambiguous_rows = df.limit(0).withColumn("_cuarentena_motivo", F.lit(None).cast("string"))
    result.count()
    ranked.unpersist()
    df.unpersist()
    return result, stats.discarded, stats.groups, ambiguous_rows
