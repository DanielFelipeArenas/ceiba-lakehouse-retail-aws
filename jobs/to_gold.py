"""Construye una instantánea Gold desde Silver completo y catálogos CSV."""
import argparse
import re
from datetime import date

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from src.common.publication import (
    argumentos_job,
    escribir_mensual,
    iniciar_publicacion,
    leer_publicacion,
    publicar,
)

# Columnas opcionales del DDL de Serving. Las columnas restantes son obligatorias.
NULLABLE = {
    "dim_fecha": {"nombre_festivo"},
    "dim_tienda": {"fecha_apertura", "fecha_cierre", "area_venta_m2", "num_cajas",
                   "gerente_zona", "latitud", "longitud"},
    "dim_tienda_horario": {"hora_apertura", "hora_cierre"},
    "dim_producto": {"ean13"},
    "dim_cliente": {"genero", "rango_edad", "municipio", "departamento"},
    "fact_pagos": {"cuotas"},
}
MAX_LENGTH = {
    "dim_fecha": {"nombre_mes": 12, "nombre_dia": 12, "nombre_festivo": 60},
    "dim_hora": {"hora_etiqueta": 5, "franja": 10},
    "dim_tienda": {"cod_tienda": 10},
    "dim_producto": {"sku": 12, "categoria": 60, "subcategoria": 60},
    "dim_medio_pago": {"tipo": 12},
    "dim_cliente": {"cliente_hash": 64},
    "agg_ventas_dia": {"categoria": 60},
}


def validar_salida(name, frame):
    errors = [F.when(F.col(c).isNull(), F.lit(f"nulo:{c}"))
              for c in frame.columns if c not in NULLABLE.get(name, ())]
    errors.extend(F.when(F.length(c) > size, F.lit(f"longitud:{c}"))
                  for c, size in MAX_LENGTH.get(name, {}).items())
    if name == "dim_cliente":
        reserved = (F.col("cliente_hash") == "0" * 64) != (F.col("cliente_sk") == -1)
        errors.append(F.when(reserved, F.lit("hash_reservado:cliente_hash")))
    if name.startswith("agg_"):
        for c in frame.columns:
            if c in {"unidades", "valor", "valor_bruto", "descuento", "iva", "valor_neto"}:
                target = "decimal(10,3)" if c == "unidades" else "decimal(14,2)"
                overflow = F.col(c).isNotNull() & F.expr(f"try_cast({c} as {target})").isNull()
                errors.append(F.when(overflow, F.lit(f"precision:{c}")))
    # Solo se trae al driver el nombre de la primera regla infringida, sin datos de la fila.
    invalid = frame.select(F.coalesce(*errors).alias("error")).where("error IS NOT NULL").first()
    if invalid is not None:
        raise ValueError(f"{name}: {invalid.error}")


def unique(frame, keys, label):
    grouped = frame.groupBy(*keys).count()
    invalid = F.col("count") > 1
    for key in keys:
        invalid |= F.col(key).isNull()
    if grouped.filter(invalid).take(1):
        raise ValueError(f"{label}: llave duplicada o nula {keys}")
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("silver", "output", "festivos", "metas", "fecha-corte"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--publication-id")
    parser.add_argument("--fecha-minima", type=date.fromisoformat, help="Fecha mínima admitida en el calendario")
    parser.add_argument("--fecha-maxima", type=date.fromisoformat, help="Fecha máxima admitida en el calendario")
    args = argumentos_job(parser)
    if args.fecha_minima and args.fecha_maxima and args.fecha_minima > args.fecha_maxima:
        parser.error("El límite inferior del calendario supera al superior")
    cutoff = date.fromisoformat(args.fecha_corte)
    spark = SparkSession.builder.appName("ceiba-to-gold").getOrCreate()
    try:
        construir_gold(spark, args, cutoff)
    finally:
        spark.stop()


def construir_gold(spark, args, cutoff):
    manifest = None
    if args.publication_id:
        manifest = leer_publicacion(spark, args.silver, args.publication_id, "silver")
        if manifest["fecha_corte"] != cutoff.isoformat():
            raise ValueError("Silver y Gold deben compartir la fecha de corte")
        manifest = {**manifest, "capa": "gold", "silver": args.silver, "metas": args.metas,
                    "festivos": args.festivos, "fecha_minima": str(args.fecha_minima),
                    "fecha_maxima": str(args.fecha_maxima)}
    if not iniciar_publicacion(spark, args.output, manifest):
        return
    spark.conf.set("spark.sql.ansi.enabled", "true")
    spark.conf.set("spark.sql.adaptive.enabled", "true")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "static")
    registrar_entradas(spark, args, cutoff)
    outputs, identified_clients = construir_modelo(spark)
    escribir_gold(outputs, identified_clients, args.output)
    if args.publication_id:
        leer_publicacion(spark, args.silver, args.publication_id, "silver")
        publicar(spark, args.output, {**manifest, "tablas": sorted(outputs)})


def registrar_entradas(spark, args, cutoff):
    for name in ("factura", "detalle_factura", "pago_factura", "cliente", "tienda",
                 "marca", "categoria", "producto", "canal_venta", "medio_pago", "horario_tienda", "divipola"):
        spark.read.parquet(f"{args.silver}/{name}").createOrReplaceTempView(name)

    def csv(path):
        return spark.read.option("header", True).csv(path)

    holidays = csv(args.festivos).selectExpr("to_date(Fecha) fecha", "`Nombre del festivo` nombre_festivo")
    # Dos festividades pueden coincidir en una fecha.
    holidays.groupBy("fecha").agg(F.concat_ws(", ", F.sort_array(F.collect_set("nombre_festivo")))
                                  .alias("nombre_festivo")).createOrReplaceTempView("festivos")
    goals = csv(args.metas)
    months = "ene feb mar abr may jun jul ago sep oct nov dic".split()
    periods = []
    monthly_headers = set()
    if "Código tienda" not in goals.columns:
        raise ValueError("Metas requiere la columna Código tienda")
    for col in goals.columns:
        if col in ("Código tienda", "Tienda"):
            continue
        match = re.fullmatch(r"([a-z]{3})-(\d{2})", col.lower())
        if not match or match[1] not in months:
            raise ValueError(f"Columna inesperada en metas: {col}")
        month_start = date(2000 + int(match[2]), months.index(match[1]) + 1, 1)
        if month_start in monthly_headers:
            raise ValueError(f"Mes duplicado en metas: {col}")
        monthly_headers.add(month_start)
        if month_start <= cutoff:
            periods.append(F.struct(F.lit(month_start).alias("fecha"),
                                    F.col(col).cast("decimal(16,2)").alias("meta_venta")))
    if not monthly_headers:
        raise ValueError("Metas requiere encabezados mensuales, por ejemplo ene-25")
    month_numbers = sorted(d.year * 12 + d.month for d in monthly_headers)
    if month_numbers[-1] - month_numbers[0] + 1 != len(month_numbers):
        raise ValueError("Faltan columnas mensuales entre el primer y el último período de metas")
    # Un corte anterior al primer mes produce una tabla vacía con el mismo esquema.
    monthly_values = F.array(*periods).cast("array<struct<fecha:date,meta_venta:decimal(16,2)>>")
    goals.select(F.upper(F.trim("Código tienda")).alias("cod_tienda"),
                 F.explode(monthly_values).alias("m")).select("cod_tienda", "m.*").dropna(
                     subset=["meta_venta"]).createOrReplaceTempView("metas")
    if args.fecha_minima or args.fecha_maxima:
        dates = spark.sql("SELECT fecha FROM factura UNION ALL SELECT fecha FROM metas")
        outside = F.lit(False)
        if args.fecha_minima:
            outside |= F.col("fecha") < F.lit(args.fecha_minima)
        if args.fecha_maxima:
            outside |= F.col("fecha") > F.lit(args.fecha_maxima)
        if not dates.filter(outside).isEmpty():
            raise ValueError("Una fecha de factura o meta excede el dominio configurado")
    spark.range(1).select(F.to_date(F.lit(args.fecha_corte)).alias("fecha")).createOrReplaceTempView("corte")



def construir_modelo(spark):
    outputs = {}

    def model(name, query, keys):
        frame = spark.sql(query).persist()
        # Estos agregados agrupan por toda su llave; dim_hora proviene de range(24).
        # validar_salida comprueba igualmente que sus llaves no tengan nulos.
        if not name.startswith("agg_") and name != "dim_hora":
            unique(frame, keys.split(), name)
        frame.createOrReplaceTempView(name)
        outputs[name] = frame

    def dimension(name, natural_key, query):
        # 60 bits, estables entre lotes; verificar colisiones antes de publicar.
        sk = name.removeprefix("dim_") + "_sk"
        model(name, f"""select cast(conv(substr(sha2({natural_key},256),1,15),16,10) as bigint)
                     as {sk}, d.* from ({query}) d""", sk)

    dimension("dim_tienda", "cod_tienda", "select * from tienda")
    dimension("dim_canal", "cod_canal", "select upper(trim(cod_canal)) cod_canal,nombre,boolean(es_digital) es_digital from canal_venta")
    dimension("dim_medio_pago", "cod_medio_pago", "select upper(trim(cod_medio_pago)) cod_medio_pago,nombre,tipo from medio_pago")
    dimension("dim_producto", "sku", """select upper(trim(p.sku)) sku,p.ean13,p.descripcion,
              coalesce(parent.nombre,c.nombre) categoria,c.nombre subcategoria,
              case when p.cod_marca is null and boolean(p.es_granel) then 'Sin marca'
                   else m.nombre end marca,
              case when p.cod_marca is null and boolean(p.es_granel) then false
                   else boolean(m.es_marca_propia) end es_marca_propia,p.unidad_medida,boolean(p.es_granel) es_granel,
              cast(p.tarifa_iva as decimal(4,2)) tarifa_iva from producto p
              left join categoria c on p.cod_categoria=c.cod_categoria
              left join categoria parent on c.cod_categoria_padre=parent.cod_categoria
              left join marca m on m.cod_marca=p.cod_marca""")
    dimension("dim_cliente", "cliente_hash", """select cliente_hash,tipo_documento,tipo_persona,genero,
              rango_edad,municipio,departamento,boolean(autoriza_datos) autoriza_datos
              from cliente left join divipola using(cod_municipio_dane)""")
    identified_clients = outputs["dim_cliente"]
    clients = identified_clients.unionByName(spark.sql("""select -1L cliente_sk,repeat('0',64) cliente_hash,
             'NA' tipo_documento,'NA' tipo_persona,null genero,null rango_edad,null municipio,
             null departamento,false autoriza_datos"""))
    clients.createOrReplaceTempView("dim_cliente")
    outputs["dim_cliente"] = clients
    model("dim_tienda_horario", """select t.tienda_sk,int(h.dia_semana) dia_semana,h.hora_apertura,
          h.hora_cierre,boolean(h.es_24h) es_24h from horario_tienda h left join dim_tienda t
          on upper(trim(h.cod_tienda))=t.cod_tienda cross join corte
          where date(h.vigente_desde)<=corte.fecha and
          (h.vigente_hasta is null or date(h.vigente_hasta)>=corte.fecha)""", "tienda_sk dia_semana")
    model("dim_fecha", """with limites as (select min(fecha) ini,max(fecha) fin from
          (select fecha from factura union all select fecha from metas)), calendario as
          (select explode(sequence(ini,fin,interval 1 day)) fecha from limites)
          select int(date_format(fecha,'yyyyMMdd')) fecha_sk,fecha,year(fecha) anio,quarter(fecha) trimestre,
          month(fecha) mes,element_at(split('enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',' '),month(fecha)) nombre_mes,
          weekofyear(fecha) semana_iso,weekday(fecha)+1 dia_semana,
          element_at(split('lunes martes miércoles jueves viernes sábado domingo',' '),weekday(fecha)+1) nombre_dia,
          weekday(fecha)>=5 es_fin_semana,nombre_festivo is not null es_festivo,nombre_festivo
          from calendario left join festivos using(fecha)""", "fecha_sk")
    model("dim_hora", """select int(id) hora_sk,format_string('%02d:00',id) hora_etiqueta,
          case when id<6 then 'madrugada' when id<12 then 'mañana' when id<18 then 'tarde' else 'noche' end franja
          from range(24)""", "hora_sk")
    spark.sql("""select f.cod_tienda,f.prefijo,f.numero,f.factura_id,f.es_anulada,f.anio,f.mes,
              t.tienda_sk,c.canal_sk,case when f.cliente_hash is null then -1L
              else cl.cliente_sk end cliente_sk,int(date_format(f.fecha,'yyyyMMdd')) fecha_sk,f.hora hora_sk
              from factura f left join dim_tienda t using(cod_tienda)
              left join dim_canal c using(cod_canal) left join dim_cliente cl using(cliente_hash)""").createOrReplaceTempView("cabecera")
    fields = "f.factura_id,f.fecha_sk,f.hora_sk,f.tienda_sk,f.canal_sk,f.cliente_sk,f.es_anulada,f.anio,f.mes"
    model("fact_ventas", f"""select {fields},d.linea,p.producto_sk,d.cantidad,
          cast(d.cantidad*d.precio_unitario as decimal(14,2)) valor_bruto,d.descuento_linea descuento,
          d.iva_linea iva,d.total_linea valor_neto from detalle_factura d left join cabecera f
          using(cod_tienda,prefijo,numero) left join dim_producto p using(sku)""", "factura_id linea")
    model("fact_pagos", f"""select {fields},d.secuencia,m.medio_pago_sk,d.valor,d.cuotas from pago_factura d
          left join cabecera f using(cod_tienda,prefijo,numero) left join dim_medio_pago m using(cod_medio_pago)""",
          "factura_id secuencia")
    model("fact_metas", """select int(date_format(fecha,'yyyyMMdd')) fecha_sk,tienda_sk,meta_venta
          from metas left join dim_tienda using(cod_tienda)""", "fecha_sk tienda_sk")
    model("agg_ventas_dia", """select fecha_sk,tienda_sk,canal_sk,categoria,sum(cantidad) unidades,
          sum(valor_bruto) valor_bruto,sum(descuento) descuento,sum(iva) iva,sum(valor_neto) valor_neto
          from fact_ventas join dim_producto using(producto_sk) where not es_anulada group by 1,2,3,4""",
          "fecha_sk tienda_sk canal_sk categoria")

    model("agg_marcas_dia", """select fecha_sk,tienda_sk,canal_sk,marca,es_marca_propia,
          sum(valor_neto) valor_neto from fact_ventas join dim_producto using(producto_sk)
          where not es_anulada group by 1,2,3,4,5""", "fecha_sk tienda_sk canal_sk marca es_marca_propia")
    model("agg_tickets_hora_canal", """select fecha_sk,hora_sk,tienda_sk,canal_sk,
          sum(valor_neto) valor_neto,sum(cantidad) unidades,count(distinct factura_id) numero_facturas
          from fact_ventas where not es_anulada group by 1,2,3,4""",
          "fecha_sk hora_sk tienda_sk canal_sk")
    model("agg_pagos_dia_canal", """select fecha_sk,tienda_sk,canal_sk,medio_pago_sk,
          sum(valor) valor,count(*) numero_pagos from fact_pagos where not es_anulada group by 1,2,3,4""",
          "fecha_sk tienda_sk canal_sk medio_pago_sk")

    # Una factura tiene una sola cabecera y un solo canal. Los grupos son disjuntos.
    model("agg_ventas_hora", """select fecha_sk,hora_sk,tienda_sk,
          cast(sum(valor_neto) as decimal(24,2)) valor_neto,
          cast(sum(unidades) as decimal(20,3)) unidades,sum(numero_facturas) numero_facturas
          from agg_tickets_hora_canal group by 1,2,3""", "fecha_sk hora_sk tienda_sk")
    model("agg_pagos_dia", """select fecha_sk,tienda_sk,medio_pago_sk,
          cast(sum(valor) as decimal(24,2)) valor,sum(numero_pagos) numero_pagos
          from agg_pagos_dia_canal group by 1,2,3""", "fecha_sk tienda_sk medio_pago_sk")
    return outputs, identified_clients


def escribir_gold(outputs, identified_clients, destino):
    for name, frame in outputs.items():
        validar_salida(name, frame)
    conciliar_meses(outputs["fact_pagos"].sparkSession)
    # Publicar primero los consumidores para conservar la caché de sus dependencias.
    for name in reversed(outputs):
        frame = outputs[name]
        if name in ("fact_pagos", "fact_ventas"):
            escribir_mensual(frame, f"{destino}/{name}")
        else:
            frame.write.mode("overwrite").parquet(f"{destino}/{name}")
        frame.unpersist()
        if name == "dim_cliente":
            identified_clients.unpersist()


def conciliar_meses(spark):
    """Cada perspectiva publicada debe conservar los totales vigentes de su hecho."""
    for base, medida, ramas in (
        ("fact_ventas", "valor_neto", ["agg_ventas_dia", "agg_ventas_hora", "agg_tickets_hora_canal", "agg_marcas_dia"]),
        ("fact_pagos", "valor", ["agg_pagos_dia", "agg_pagos_dia_canal"]),
    ):
        consultas = []
        for tabla in [base, *ramas]:
            condicion = "WHERE NOT es_anulada" if tabla == base else ""
            cantidad = ""
            if base == "fact_pagos":
                cantidad = ", count(*) AS n" if tabla == base else ", sum(numero_pagos) AS n"
            consultas.append(f"SELECT fecha_sk DIV 100 AS mes, sum({medida}) AS total {cantidad} "
                             f"FROM {tabla} {condicion} GROUP BY fecha_sk DIV 100")
        cantidades_distintas = " OR min(n) <> max(n)" if base == "fact_pagos" else ""
        fallo = spark.sql(f"""
            SELECT mes FROM ({" UNION ALL ".join(consultas)}) t GROUP BY mes
            HAVING count(*) <> {len(consultas)} OR min(total) <> max(total) {cantidades_distintas}
            LIMIT 1
        """).first()
        if fallo:
            raise ValueError(f"{base}: los agregados no concilian con el hecho vigente en {fallo.mes}")



if __name__ == "__main__":
    main()
