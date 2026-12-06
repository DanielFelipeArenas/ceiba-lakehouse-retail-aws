# Informe de cierre · Optimización de Silver, Gold y Serving

## Resultado vigente · vistas desde la creación del esquema

En la prueba 5 se reconstruyó Bronze a partir de Landing (histórico y lotes 1 y 2), se conciliaron los conteos por fuente y lote, y se ejecutaron Silver, Gold y Load Serving. Dos bases PostgreSQL nuevas recibieron **la misma salida Gold**. En la primera se aplicó el esquema inicial actualizado, con 13 tablas y 2 vistas. En la base de control se usó el DDL anterior de 15 tablas. Ambas se midieron sin ejecutar la migración 003 ni ajustar índices. La entrada Landing y sus catálogos preparados se reutilizaron. La prueba se hizo en local.

| Diseño | Tablas sin índices (MiB) | Índices (MiB) | Base completa (MiB) |
|---|---:|---:|---:|
| Origen local · retail_local | 426,76 | 189,41 | 624,01 |
| Sin vistas · 15 tablas | 396,16 | 282,45 | 686,35 |
| Con vistas · 13 tablas y 2 vistas | 343,09 | 247,21 | 598,11 |

Se usó 1 MiB = 1.048.576 bytes. Las dos primeras columnas suman `pg_table_size` y `pg_indexes_size` sobre las tablas físicas de cada esquema de negocio. La tercera usa `pg_database_size` e incluye catálogos y demás objetos. La primera lectura inmediatamente después de cada carga fue **597,99 MiB con vistas** y **686,35 MiB sin vistas**. En la medición conjunta del cuadro, el diseño con vistas quedó 25,89 MiB por debajo de la meta de 624 MiB. La diferencia entre diseños fue 88,24 MiB.

**Tiempos de reloj.** Bronze 196,78 s, Silver 282,34 s, Gold 123,75 s. La carga PostgreSQL tardó 114,79 s con vistas y 156,65 s sin vistas. El recorrido Bronze → Serving sumó 717,66 s con vistas. La suite local de 28 pruebas pasó antes del recorrido.

**Contrato de lectura.** Se contrastó el inventario explícito de 15 modelos de `jobs/load_serving.py` con las relaciones de ambos esquemas. Coincidieron los nombres, el orden de columnas, los tipos SQL con precisión y escala y los conteos de los 15 modelos con Gold. Las dos vistas conservan su grano declarado y devolvieron cero filas sobrantes por clave. Las nueve rutas del OpenAPI 1.0.2 de Viviana (ocho funcionales y opciones de filtros) conservan sus fuentes declaradas. El resumen de ventas usa `agg_tickets_hora_canal` y la mezcla de pagos filtrada por canal usa `agg_pagos_dia_canal`. Ambas fuentes siguen siendo físicas. La validación cubrió el contrato SQL local; el despliegue HTTP y sus latencias quedan fuera de esta medición.

| Vista | Filas leídas | Diferencias frente a su Parquet Gold |
|---|---:|---:|
| agg_ventas_hora | 471,336 | 0 |
| agg_pagos_dia | 329,412 | 0 |

Se importaron los dos Parquet Gold a tablas temporales de verificación y se usó `EXCEPT ALL` en ambos sentidos sobre todas las columnas. Las dos comparaciones se hicieron después de medir el tamaño. El cambio conserva los seis agregados en Gold. En PostgreSQL se eliminan del almacenamiento físico 800.748 filas derivables y sus índices; sus resultados siguen accesibles por SELECT.

El inventario de fuentes se tomó del campo `x-serving-model` de cada ruta en `docs/openapi.yaml` de la copia local de Viviana. El OpenAPI define lo que lee cada ruta; la lista completa de 15 modelos está en el cargador.

| Ruta del tablero | Relaciones declaradas |
|---|---|
| /v1/kpis/sales-summary | agg_tickets_hora_canal, dim_canal, dim_fecha, dim_tienda |
| /v1/kpis/store-ranking | agg_tickets_hora_canal, dim_canal, dim_fecha, dim_tienda, fact_metas |
| /v1/kpis/sales-mix | agg_pagos_dia_canal, agg_ventas_dia, dim_canal, dim_fecha, dim_medio_pago, dim_tienda |
| /v1/kpis/sales-targets | agg_ventas_dia, dim_fecha, dim_tienda, fact_metas |
| /v1/kpis/sales-map | agg_ventas_dia, dim_canal, dim_fecha, dim_tienda |
| /v1/kpis/products | agg_marcas_dia, agg_ventas_dia, dim_canal, dim_fecha, dim_tienda |
| /v1/kpis/sales-by-time | agg_tickets_hora_canal, dim_canal, dim_fecha, dim_hora, dim_tienda |
| /v1/stores/open-status | dim_tienda, dim_tienda_horario |
| /v1/kpis/filter-options | dim_canal, dim_tienda |

Bases locales en el puerto 5434: `ceiba_star_local_20261205_v5` y `ceiba_star_local_20261205_v5_control`. Evidencia de ambas cargas y de la comparación en `data/prueba_integral_20261205_v5/`, incluidos `validacion_diseno.json`, `calidad.json`, `tiempos.json` y `control_tiempos.json`.

## Antecedentes de la prueba 4

**Prueba 4 · diseño anterior de 15 tablas.** En la cuarta prueba, PostgreSQL ocupó **719.928.343 bytes (719,93 MB; 686,58 MiB)** inmediatamente después de la carga. La base tenía **15 tablas físicas y cero vistas**. En la misma revisión, la copia local de referencia `retail_local` ocupó 654.156.303 bytes. La salida del pipeline fue **65,77 MB mayor (10,05 %)**. El objetivo de producir una base Serving más pequeña que esa referencia quedó pendiente con ese diseño.

## Evolución de las pruebas locales

Se usó el histórico con los lotes 1 y 2, corte al 31 de agosto de 2026 y Glue 5 local con dos hilos, 4 GB de memoria del driver y dos particiones de shuffle. La cuarta prueba volvió a ejecutar la suite, Silver, Gold y Load Serving desde el mismo Bronze en una base nueva. Solo se aplicó `001_dw_schema.sql` para crear las tablas vacías. Después del cargador se midió el tamaño con `pg_database_size` y la auditoría hizo consultas de lectura.

| Medida | Prueba 1 | Prueba 2 | Prueba 3 | Prueba 4 |
|---|---:|---:|---:|---:|
| Silver (s) | 494,70 | 334,60 | 290,13 | 301,44 |
| Gold (s) | 126,70 | 120,60 | 122,40 | 124,70 |
| Load Serving (s) | 175,10 | ≈179 | 136,87 | 153,66 |
| Silver + Gold + carga (s) | 796,50 | ≈634,20 | 549,40 | 579,80 |
| Parquet Silver (MB) | 460,01 | 172,21 | 172,32 | 172,31 |
| PostgreSQL inmediatamente después del cargador (MB) | — | 720,03 | 719,67 | **719,93** |

Los tiempos incluyen el arranque de cada proceso y excluyen la suite y la auditoría. En la cuarta corrida pasaron las 28 pruebas automáticas en 26,63 s de reloj. Las pruebas 3 y 4 usaron claves HMAC locales temporales distintas, lo que puede influir en los tamaños. Las cifras de MB usan unidades decimales.

**Medición histórica de la migración.** En la prueba 3, la carga produjo 719.674.391 bytes. A continuación se ejecutó por separado `003_compactar_serving.sql` durante 35,59 s. Esa operación cambió dos tablas por vistas y reconstruyó índices; luego se midieron 608.394.263 bytes. Los 111.280.128 bytes de diferencia corresponden a ese paso posterior. La prueba 4 terminó con el esquema que dejó el cargador.

## Qué cambió y por qué

| Etapa | Cambios y decisiones |
|---|---|
| **Silver · reglas y trazabilidad** | Se conservaron los campos de control de Bronze durante la deduplicación. En las cuatro salidas grandes se conserva `_lote` y se retiran el hash de registro, origen, fuente y fecha de ingesta después de su uso. Las copias de texto usadas para auditar conversiones también se descartan. La versión ganadora sigue pasando por validación de negocio. |
| **Silver · rendimiento** | Se evitó escribir cuarentenas vacías y se incorporó la limpieza de salidas de cuarentena obsoletas al repetir una corrida. La búsqueda de colisiones agrupa por identificador de factura. Detalles y pagos se cruzan con un calendario reducido, se escriben por separado y liberan su caché al terminar. Spark puede decidir si difunde el calendario según su tamaño. En el Bronze local, los nombres de fuente se resuelven antes de filtrar. |
| **Gold · modelo y control** | Se conservaron el detalle de ventas y pagos, los seis agregados y el nivel de detalle que requieren los KPI. Se verificaron el contrato de salida y la conciliación mensual. Los hechos detallados permanecen en Gold y Serving recibe dimensiones, metas y agregados. |
| **Serving · carga y espacio** | Se ordenan las filas por clave en tablas temporales antes de insertarlas y se preparan lotes con PyArrow para la operación COPY de PostgreSQL. El cargador conserva las claves e índices definidos en el esquema inicial. En las corridas anteriores, la migración opcional compartió con la carga un bloqueo de base de datos para serializar el mantenimiento. |

La mayor reducción de archivos ocurrió en Silver entre las pruebas 1 y 2. En la cuarta prueba sus Parquet ocuparon 172,31 MB. Se mantuvo la granularidad de los agregados para conservar las consultas que puede responder el tablero.

## Calidad de la salida directa · prueba 4

- **Bronze a Silver.** Las 11 conciliaciones dieron cero diferencias. Se eliminaron 1.874 duplicados exactos y 7.594 versiones anteriores. Todas las categorías de cuarentena registraron cero filas.
- **Silver y Gold.** Los conteos leídos de los Parquet de las 12 salidas Silver y las 17 salidas Gold coincidieron con la prueba 3.
- **PostgreSQL.** Se contaron 5.001.819 filas físicas. Cada una de las 15 tablas coincidió con su salida Gold. Se encontraron 0 duplicados por clave, 0 faltantes obligatorios, 0 cadenas vacías o de solo espacios y 99.607 celdas NULL opcionales. Las 23 claves foráneas estaban validadas.
- **Destino.** Base `ceiba_star_local_20261205_v4`, esquema `dw`, en el contenedor `ceiba-retail-postgres`, puerto local `5434`. La evidencia de esta corrida está en `data/prueba_integral_20261205_v4/`: tiempos por etapa, registro de la primera medición de tamaño, inventario de Parquet, conciliación y auditoría SQL por tabla y columna.

## Decisiones de integración y alcance en AWS

**Orquestación por lote.** Step Functions controla la secuencia Bronze → Silver → Gold → Load Serving. Se acordó conservar el marcador de publicación como comprobación adicional de que los archivos pertenecen a la ejecución esperada. El marcador detecta ciertos cruces y reintentos; por sí solo no bloquea S3 ni pone lotes en cola. Para el flujo académico a demanda, la pauta propuesta es iniciar el siguiente lote cuando el anterior termine Load Serving. La serialización global queda para revisión con el responsable de la infraestructura.

**Nombres y entrega.** El módulo de reglas pasó de `reglas.py` a `rules.py` y el módulo compartido de publicación a `publication.py`. Se verificaron las importaciones de Silver, Gold y Load Serving en la imagen de Glue 5. Los commits quedan a cargo del autor, con mensajes en inglés bajo la convención Conventional Commits.

**Alcance de las pruebas.** Pasaron las **28 pruebas automáticas** y se completó el flujo local desde Bronze existente hasta una base nueva. La prueba 3 utilizó una clave HMAC temporal, que puede afectar ligeramente la compresión. En AWS, la configuración prevé `ceiba/hmac-documento` para Silver, lectura de S3 para Gold y `ceiba/neon-dw` con TLS para Load Serving. La prueba 3 se ejecutó sin `--publication-id` y aplicó únicamente los scripts 001 y 003. Para el despliegue en AWS quedan pendientes los scripts y `src.zip` actualizados, los valores de los secretos y una preparación de PostgreSQL. Step Functions pasa `--publication-id` a Load Serving, que comprueba la existencia de `dw.control_publicacion`. Antes de la primera carga administrada, el responsable del DW debe crear esa tabla en Neon si aún falta. El script previsto para ello es `sql/dw/004_publication_control.sql`. La verificación en AWS y el lote 3 de la sustentación siguen pendientes.

## Evidencia

[Prueba 1 · Línea base local y primera compactación](informe_1_2026-12-05.md) · [Prueba 2 · Reducción de Silver y carga ordenada](informe_2_2026-12-05.md) · [Prueba 3 · Tiempos, conciliación y calidad por columna](informe_3_2026-12-05.md)
