# Prueba local de julio y agosto de 2026

Se ejecutaron los jobs del repositorio en la imagen de Glue 5.0. La entrada fueron los archivos completos CSV de julio y JSONL de agosto. Se usaron las funciones de lectura, normalización, hash y verificación de reingesta de la copia de Aura con Iceberg local. El histórico aportó los 120.011 clientes restaurados y los maestros completos; se excluyeron sus ventas, detalles y pagos para medir únicamente los dos lotes. Sin ejecución en AWS ni carga a Neon.

## Conciliación

| Tabla | Histórico de referencia | Julio | Agosto | Duplicados exactos | Versiones desplazadas | Cuarentena | Silver final |
|---|---:|---:|---:|---:|---:|---:|---:|
| factura | 0 | 40,419 | 40,210 | 321 | 1 | 0 | 80,307 |
| detalle_factura | 0 | 151,280 | 150,755 | 1,217 | 3 | 0 | 300,815 |
| pago_factura | 0 | 41,952 | 41,725 | 336 | 1 | 0 | 83,340 |
| cliente | 120,011 | 2,628 | 2,622 | 0 | 2,894 | 0 | 122,367 |

Las cuatro llaves que parecían ambiguas en agosto difieren únicamente en la representación JSON de subtotal, descuento, IVA y total. La comparación independiente en decimal dio igualdad para los cuatro pares. El hash normalizado de Aura los clasifica como duplicados exactos. Las versiones desplazadas se contabilizan por separado.

## Gold por mes de factura

Los importes incluyen anuladas en el hecho atómico. El cálculo de agregados excluye el estado A, supuesto de esta prueba. Se fijaron America/Bogota para horas sin offset y el 31 de agosto de 2026 como fecha de referencia y corte.

| Hecho | Año y mes | Filas | Importe COP |
|---|---|---:|---:|
| fact_ventas | 2025-01 | 134 | 6175860.40 |
| fact_ventas | 2025-02 | 129 | 6507082.59 |
| fact_ventas | 2025-03 | 117 | 2638407.91 |
| fact_ventas | 2025-04 | 160 | 6633947.00 |
| fact_ventas | 2025-05 | 160 | 6984115.90 |
| fact_ventas | 2025-06 | 186 | 11413882.00 |
| fact_ventas | 2025-07 | 132 | 7481672.40 |
| fact_ventas | 2025-08 | 197 | 6664040.16 |
| fact_ventas | 2025-09 | 142 | 7309607.74 |
| fact_ventas | 2025-10 | 172 | 8076211.60 |
| fact_ventas | 2025-11 | 224 | 11138126.20 |
| fact_ventas | 2025-12 | 179 | 8295801.28 |
| fact_ventas | 2026-01 | 185 | 7767148.26 |
| fact_ventas | 2026-02 | 145 | 4369134.39 |
| fact_ventas | 2026-03 | 172 | 8167943.78 |
| fact_ventas | 2026-04 | 133 | 6563984.00 |
| fact_ventas | 2026-05 | 246 | 10480966.83 |
| fact_ventas | 2026-06 | 878 | 38049858.81 |
| fact_ventas | 2026-07 | 149,186 | 6099804830.22 |
| fact_ventas | 2026-08 | 147,938 | 6020423258.07 |
| fact_pagos | 2025-01 | 46 | 6175860.40 |
| fact_pagos | 2025-02 | 41 | 6507082.59 |
| fact_pagos | 2025-03 | 34 | 2638407.91 |
| fact_pagos | 2025-04 | 48 | 6633947.00 |
| fact_pagos | 2025-05 | 42 | 6984115.90 |
| fact_pagos | 2025-06 | 56 | 11413882.00 |
| fact_pagos | 2025-07 | 46 | 7481672.40 |
| fact_pagos | 2025-08 | 58 | 6664040.16 |
| fact_pagos | 2025-09 | 42 | 7309607.74 |
| fact_pagos | 2025-10 | 49 | 8076211.60 |
| fact_pagos | 2025-11 | 58 | 11138126.20 |
| fact_pagos | 2025-12 | 60 | 8295801.28 |
| fact_pagos | 2026-01 | 55 | 7767148.26 |
| fact_pagos | 2026-02 | 42 | 4369134.39 |
| fact_pagos | 2026-03 | 44 | 8167943.78 |
| fact_pagos | 2026-04 | 42 | 6563984.00 |
| fact_pagos | 2026-05 | 69 | 10480966.83 |
| fact_pagos | 2026-06 | 244 | 38049858.81 |
| fact_pagos | 2026-07 | 41,350 | 6099804830.22 |
| fact_pagos | 2026-08 | 40,914 | 6020423258.07 |

Algunos registros llegaron en julio o agosto con fecha de factura de meses anteriores. El mes de la tabla anterior corresponde al calendario de la venta; el lote identifica el momento de entrega.

## Silver por lote de procedencia de la versión ganadora

| Tabla | Base inicial | Julio | Agosto |
|---|---:|---:|---:|
| factura | 0 | 40,257 | 40,050 |
| detalle_factura | 0 | 150,678 | 150,137 |
| pago_factura | 0 | 41,783 | 41,557 |
| cliente | 117,154 | 2,591 | 2,622 |

## Alcance de metas y hallazgo para Javier

Con el catálogo completo, Gold detuvo fact_metas por una llave de tienda sin resolver. BOG025 tiene una meta de 38.600.000 COP en septiembre de 2026 y todavía no figura en el maestro restaurado. Para la prueba bimestral se seleccionaron las columnas jul-26 y ago-26 del catálogo original. Los archivos fuente permanecen intactos. Gold se ajustó para representar como «Sin marca» los productos a granel cuyo código de marca está ausente. Los 52 productos sin marca del maestro son a granel; se conservan sus ventas. Un código presente sin referencia sigue fallando la validación. Antes de publicar el catálogo completo, incorporar el maestro correspondiente o acordar cómo tratar metas futuras.

## Repetición de agosto

Se releyeron los cuatro conjuntos del lote de agosto y se aplicó la verificación de Aura contra las filas Bronze ya registradas. Se volvieron a ejecutar Silver y Gold con la misma clave HMAC de prueba, las mismas fechas y destinos distintos. Se compararon todas las columnas en ambas direcciones mediante exceptAll, que conserva la multiplicidad de las filas.

| Salida | Primera | Repetición | Solo primera | Solo repetición |
|---|---:|---:|---:|---:|
| gold/agg_pagos_dia | 36,124 | 36,124 | 0 | 0 |
| gold/agg_ventas_dia | 120,693 | 120,693 | 0 | 0 |
| gold/agg_ventas_hora | 51,362 | 51,362 | 0 | 0 |
| gold/dim_canal | 4 | 4 | 0 | 0 |
| gold/dim_cliente | 122,368 | 122,368 | 0 | 0 |
| gold/dim_fecha | 608 | 608 | 0 | 0 |
| gold/dim_hora | 24 | 24 | 0 | 0 |
| gold/dim_medio_pago | 7 | 7 | 0 | 0 |
| gold/dim_producto | 3,465 | 3,465 | 0 | 0 |
| gold/dim_tienda | 150 | 150 | 0 | 0 |
| gold/dim_tienda_horario | 1,050 | 1,050 | 0 | 0 |
| gold/fact_metas | 295 | 295 | 0 | 0 |
| gold/fact_pagos | 83,340 | 83,340 | 0 | 0 |
| gold/fact_ventas | 300,815 | 300,815 | 0 | 0 |
| silver/_quarantine/canal_venta/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/categoria/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/cliente/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/cliente/missing_document_or_hash | 0 | 0 | 0 | 0 |
| silver/_quarantine/detalle_factura/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/detalle_factura/invalid_cast_or_key | 0 | 0 | 0 | 0 |
| silver/_quarantine/detalle_factura/invoice_not_found | 0 | 0 | 0 | 0 |
| silver/_quarantine/factura/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/factura/client_hash_not_found | 0 | 0 | 0 | 0 |
| silver/_quarantine/factura/factura_id_collision | 0 | 0 | 0 | 0 |
| silver/_quarantine/factura/invalid_cast_or_key | 0 | 0 | 0 | 0 |
| silver/_quarantine/horario_tienda/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/marca/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/medio_pago/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/pago_factura/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/pago_factura/invalid_cast_or_key | 0 | 0 | 0 | 0 |
| silver/_quarantine/pago_factura/invoice_not_found | 0 | 0 | 0 | 0 |
| silver/_quarantine/producto/ambiguous_versions | 0 | 0 | 0 | 0 |
| silver/_quarantine/tienda/missing_divipola_or_zone | 0 | 0 | 0 | 0 |
| silver/canal_venta | 4 | 4 | 0 | 0 |
| silver/categoria | 58 | 58 | 0 | 0 |
| silver/cliente | 122,367 | 122,367 | 0 | 0 |
| silver/detalle_factura | 300,815 | 300,815 | 0 | 0 |
| silver/divipola | 62 | 62 | 0 | 0 |
| silver/factura | 80,307 | 80,307 | 0 | 0 |
| silver/horario_tienda | 1,246 | 1,246 | 0 | 0 |
| silver/marca | 400 | 400 | 0 | 0 |
| silver/medio_pago | 7 | 7 | 0 | 0 |
| silver/pago_factura | 83,340 | 83,340 | 0 | 0 |
| silver/producto | 3,465 | 3,465 | 0 | 0 |
| silver/tienda | 150 | 150 | 0 | 0 |

## Control de importes

Los hechos de ventas y pagos suman cada uno 12.284.945.879,54 COP. Al excluir anuladas, los tres agregados (ventas diarias, ventas por hora y pagos diarios) suman cada uno 12.132.753.517,29 COP. Las 295 metas de tienda y mes suman 12.720.000.000,00 COP. Importes verificados sobre el Parquet de la primera ejecución.


## Verificación posterior con el catálogo completo

Se confirmó BOG025 en la fila 2 de las novedades de tiendas del lote 3, con apertura el 5 de septiembre de 2026. Tras aplicar el corte mensual en Gold se volvió a ejecutar el job en Glue 5.0 local con el Silver real del bimestre, el CSV de metas completo y corte 2026-08-31. Las 2.921 metas acumuladas coincidieron por tienda, mes e importe con el CSV hasta agosto. El subconjunto de julio y agosto coincide con las 295 metas anteriores y suma 12.720.000.000 COP. Se compararon todas las columnas de los tres agregados contra la salida anterior: coincidieron las 120.693 filas de ventas diarias, 51.362 de ventas por hora y 36.124 de pagos diarios. La inclusión de BOG025 requiere el maestro de septiembre cuando se avance el corte a ese mes.

## Regresión del histórico, novedades y consultas por canal

- Se contrastaron las llaves compuestas de julio con el histórico restaurado en PostgreSQL: 417 llaves de factura de julio ya estaban en el histórico. Se comprobó en detalle ADZ001/FV01/5386: los hashes del encabezado, cuatro renglones y un pago coincidieron entre ambas fuentes. Procesar ambas copias conservó una factura, cuatro renglones y un pago.
- Se procesaron 150 tiendas históricas y tres novedades reales. BOG025 entró como nueva, NEI001 y NEI002 conservaron su actualización del lote 3; quedaron 151 tiendas y cero conflictos en esta prueba. Se probó la transformación de tiendas, no la ingesta integral del lote 3.
- Con el Silver real del bimestre, Gold y la carga local a PostgreSQL 16 generaron 243.079 filas de marcas, 58.248 de tickets por hora y canal y 44.447 de pagos por canal. En los tres casos se recuperaron 12.132.753.517,29 COP. Al reagrupar al grano anterior hubo cero diferencias por grupo en importes, y también en unidades, facturas o pagos donde correspondía. Se contaron 79.320 facturas vigentes y 82.306 pagos. La base completa de prueba ocupó 128 MB.
