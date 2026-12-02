"""Construye una instantánea Gold desde Silver completo y catálogos CSV."""
import argparse
from datetime import date
import re

from pyspark.sql import SparkSession, functions as F


def unique(frame, keys, label):
    grouped = frame.groupBy(*keys).count()
    invalid = F.col("count") > 1
    for key in keys:
        invalid |= F.col(key).isNull()
    if grouped.filter(invalid).take(1):
        raise ValueError(f"{label}: llave duplicada o nula {keys}")
    return frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("silver", "output", "festivos", "metas", "fecha-corte"):
        parser.add_argument("--" + name, required=True)
    args, _ = parser.parse_known_args()
    cutoff = date.fromisoformat(args.fecha_corte)
    spark = SparkSession.builder.appName("ceiba-to-gold").getOrCreate()
    spark.conf.set("spark.sql.ansi.enabled", "true")
    spark.conf.set("spark.sql.sources.partitionOverwriteMode", "static")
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
    monthly_headers = 0
    for col in goals.columns:
        match = re.fullmatch(r"([a-z]{3})-(\d{2})", col.lower())
        if match and match[1] in months:
            monthly_headers += 1
            month_start = date(2000 + int(match[2]), months.index(match[1]) + 1, 1)
            if month_start > cutoff:
                continue
            periods.append(F.struct(F.lit(month_start).alias("fecha"),
                                    F.col(col).cast("decimal(16,2)").alias("meta_venta")))
    if not monthly_headers:
        raise ValueError("Metas requiere encabezados mensuales, por ejemplo ene-25")
    # Un corte anterior al primer mes produce una tabla vacía con el mismo esquema.
    monthly_values = F.array(*periods).cast("array<struct<fecha:date,meta_venta:decimal(16,2)>>")
    goals.select(F.upper(F.trim("Código tienda")).alias("cod_tienda"),
                 F.explode(monthly_values).alias("m")).select("cod_tienda", "m.*").dropna(
                     subset=["meta_venta"]).createOrReplaceTempView("metas")
    spark.range(1).select(F.to_date(F.lit(args.fecha_corte)).alias("fecha")).createOrReplaceTempView("corte")
    outputs = {}

    def model(name, query, keys):
        frame = unique(spark.sql(query).persist(), keys.split(), name)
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
    clients = outputs["dim_cliente"].unionByName(spark.sql("""select -1L cliente_sk,repeat('0',64) cliente_hash,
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
    spark.sql("""select f.*,t.tienda_sk,c.canal_sk,case when f.cliente_hash is null then -1L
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
    model("agg_ventas_hora", """select fecha_sk,hora_sk,tienda_sk,sum(valor_neto) valor_neto,
          sum(cantidad) unidades,count(distinct factura_id) numero_facturas from fact_ventas
          where not es_anulada group by 1,2,3""", "fecha_sk hora_sk tienda_sk")
    model("agg_pagos_dia", """select fecha_sk,tienda_sk,medio_pago_sk,sum(valor) valor,count(*) numero_pagos
          from fact_pagos where not es_anulada group by 1,2,3""", "fecha_sk tienda_sk medio_pago_sk")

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

    for name, frame in outputs.items():
        required = [c for c in frame.columns if c.endswith("_sk")]
        required += {"fact_ventas": ["cantidad","valor_bruto","descuento","iva","valor_neto"],
                     "fact_pagos": ["valor"], "dim_producto": ["categoria","subcategoria","marca"]}.get(name, [])
        if frame.na.drop(subset=required).count() != frame.count():
            raise ValueError(f"{name}: dimensión o medida sin resolver")
    for name, frame in outputs.items():
        writer = frame.write.mode("overwrite")
        if name in ("fact_pagos", "fact_ventas"):
            writer = writer.partitionBy("anio", "mes")
        writer.parquet(f"{args.output}/{name}")
    spark.stop()


if __name__ == "__main__":
    main()
