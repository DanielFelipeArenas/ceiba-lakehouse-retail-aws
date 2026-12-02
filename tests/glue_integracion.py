"""Prueba integrada con un catálogo Iceberg local en la imagen de Glue 5."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobs import to_gold, to_silver


def run(root):
    spark = SparkSession.builder.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    spark.sql("create namespace glue_catalog.bronze")
    values = dict(cod_tienda="T1", prefijo="F", numero="1", fecha_hora="2026-07-10T15:00:00.123456Z",
                  updated_at="2026-07-10T15:00:00.123456Z", estado="V", cod_canal="C", total="20",
                  linea="1", cantidad="2", precio_unitario="10", descuento_linea="0", iva_linea="0",
                  total_linea="20", sku="SKU", secuencia="1", valor="20", cod_medio_pago="M",
                  tipo_documento="CC", numero_documento="123", autoriza_datos="true", formato="F",
                  cod_municipio_dane="05001", cod_zona="Z", nombre="Nombre", num_caja="1")
    masters = {
        "canal_venta": dict(cod_canal="C", nombre="Local", es_digital="false"),
        "medio_pago": dict(cod_medio_pago="M", nombre="Efectivo", tipo="efectivo"),
        "marca": dict(cod_marca="B", nombre="Marca", es_marca_propia="true"),
        "categoria": dict(cod_categoria="K", nombre="Categoria", cod_categoria_padre=None),
        "producto": dict(sku="SKU", ean13=None, descripcion="A", cod_categoria="K", cod_marca="B",
                         unidad_medida="UN", es_granel="false", tarifa_iva="0"),
        "horario_tienda": dict(cod_tienda="T1", dia_semana="1", vigente_desde="2025-01-01",
                               vigente_hasta=None, hora_apertura="08:00", hora_cierre="18:00", es_24h="false"),
    }
    for table, row in {**{t: {c: values.get(c) for c in cols} for t, cols in to_silver.SOURCE_COLUMNS.items()},
                       **masters}.items():
        if table == "cliente":
            row["cod_municipio_dane"] = "5001"
        df = spark.range(1).select(*[F.lit(v).cast("string").alias(k) for k,v in row.items()])
        df = df.select("*", F.lit("uri").alias("_origen"), F.lit("neon").alias("_fuente"),
                       F.lit("base_inicial").alias("_lote"), F.current_timestamp().alias("_fecha_ingesta"),
                       F.lit("hash").alias("_hash_registro"))
        df.writeTo(f"glue_catalog.bronze.{table}").using("iceberg").create()
        if table in {"factura", "detalle_factura", "pago_factura", "tienda"}:
            lote = df.withColumn("_lote", F.lit("lote_01")).withColumn("_fuente", F.lit("lotes"))
            if table == "tienda":
                lote = (lote.withColumn("nombre", F.lit("Tienda actualizada"))
                        .withColumn("updated_at", F.lit("2026-09-05T12:00:00Z"))
                        .withColumn("_hash_registro", F.lit("actualizada")))
            lote.writeTo(f"glue_catalog.bronze.{table}").append()
    geo = root / "geo.csv"
    geo.write_text("cod_municipio_dane,municipio,departamento,region\n5001,Medellin,Antioquia,Andina\n")
    holidays = root / "festivos.csv"
    holidays.write_text("Fecha,Nombre del festivo\n2026-07-20,Independencia\n")
    goals = root / "metas.csv"
    goals.write_text("Código tienda,jul-26\nT1,100\n", encoding="utf8")
    silver, gold = str(root / "silver"), str(root / "gold")
    sys.argv = ["silver", "--bronze-database", "bronze", "--output", silver, "--divipola", str(geo),
                "--estados-anulados", "ANULADA"]
    to_silver.main()
    sys.argv = ["gold", "--silver", silver, "--output", gold, "--festivos", str(holidays),
                "--metas", str(goals), "--fecha-corte", "2026-07-31"]
    to_gold.main()
    spark = SparkSession.builder.getOrCreate()
    for table, measure in [("fact_ventas","valor_neto"), ("fact_pagos","valor"), ("agg_ventas_dia","valor_neto"),
                           ("agg_ventas_hora","valor_neto"), ("agg_pagos_dia","valor")]:
        rows = spark.read.parquet(f"{gold}/{table}").collect()
        assert len(rows) == 1 and rows[0][measure] == 20, table
    for table in ("cliente", "tienda", "divipola"):
        assert spark.read.parquet(f"{silver}/{table}").first().cod_municipio_dane == "05001", table
    assert spark.read.parquet(f"{gold}/dim_tienda").select("nombre").first().nombre == "Tienda actualizada"
    for table, measure in (("agg_marcas_dia", "valor_neto"), ("agg_tickets_hora_canal", "valor_neto"),
                           ("agg_pagos_dia_canal", "valor")):
        rows = spark.read.parquet(f"{gold}/{table}").collect()
        assert len(rows) == 1 and rows[0][measure] == 20
    assert spark.read.parquet(f"{gold}/agg_tickets_hora_canal").first().numero_facturas == 1
    client = spark.read.parquet(f"{gold}/dim_cliente").filter("cliente_sk <> -1").first()
    assert (client.municipio, client.departamento) == ("Medellin", "Antioquia")
    assert spark.read.parquet(f"{gold}/fact_metas").first().fecha_sk == 20260701


if __name__ == "__main__":
    with TemporaryDirectory() as path:
        run(Path(path))
