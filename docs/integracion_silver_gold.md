# Entrega de Silver y Gold para el módulo ETL

Los jobs se publican por separado. Javier puede apuntar `script_location` a cada script versionado en S3 y encadenar las ejecuciones de Glue 5.0 después de que Bronze termine el histórico y los lotes disponibles.

| Job | Script y dependencias | Argumentos del proyecto |
|---|---|---|
| Silver | `jobs/to_silver.py` y el ZIP producido por `python scripts/empaquetar_src.py` en `--extra-py-files` | `--bronze-database`, `--output`, `--divipola`, `--hash-secret-id`, `--estados-anulados`; opcionales `--fecha-referencia`, `--timezone-bronze`, `--cuarentena` |
| Gold | `jobs/to_gold.py` | `--silver` (salida exacta de Silver), `--output`, `--festivos`, `--metas`, `--fecha-corte` (AAAA-MM-DD para el horario vigente y el último mes de metas incluido) |

En Silver usar `--datalake-formats=iceberg`. En el valor de `--conf` de Glue, pasar las siguientes configuraciones Spark separadas con ` --conf `:

```text
spark.sql.catalog.glue_catalog=org.apache.iceberg.spark.SparkCatalog
spark.sql.catalog.glue_catalog.catalog-impl=org.apache.iceberg.aws.glue.GlueCatalog
spark.sql.catalog.glue_catalog.io-impl=org.apache.iceberg.aws.s3.S3FileIO
spark.sql.catalog.glue_catalog.warehouse=s3://<bucket>/<prefijo-bronze>/
```

**Entrada.** La base indicada debe exponer las tablas por entidad y los cinco metadatos del contrato v2 de Aura. Si la base desplegada aún contiene exclusivamente los tres metadatos anteriores, usar la base migrada que publique Aura. Para pruebas locales se conserva la entrada histórica `--input` de Parquet. La zona sin offset y los estados anulados se acuerdan con la fuente. La clave HMAC debe ser estable y tener al menos 32 bytes. Secrets Manager admite texto o JSON con la propiedad `hmac_key`.

**Catálogos.** Los tres CSV son UTF-8 con coma. DIVIPOLA empieza en la fila de encabezados del XLSX (fila 4) y conserva códigos como texto. Festivos empieza en la fila 1 y entrega la fecha como AAAA-MM-DD. Metas empieza en la fila 3, conserva las columnas mensuales y deja vacías las celdas sin meta.

**Publicación.** Los jobs reconstruyen una instantánea completa desde las tablas disponibles. Usar prefijos distintos por capa y por ejecución, por ejemplo `silver/runs/<id>/` y `gold/runs/<id>/`. No escribir sobre la versión que los consumidores están leyendo. Step Functions debe iniciar Gold solo al terminar Silver y publicar la ubicación para Athena o la carga a Neon solo después del éxito de Gold. Un intento fallido queda aislado en su prefijo. Los permisos del rol incluyen lectura de catálogo y datos Bronze, lectura de catálogos CSV, acceso al secreto HMAC para Silver y escritura en los prefijos de salida. Javier administra recursos y ciclo de vida desde Terraform.

**Modelo.** Gold publica ocho dimensiones, tres hechos y tres agregados. Los hechos de ventas y pagos llevan particiones por año y mes de la factura en Colombia. El DDL en `sql/dw/001_esquema_dw.sql` crea el subconjunto de 12 tablas de consulta. Las llaves derivadas del código de negocio usan 60 bits de SHA-256, con comprobación de colisiones y almacenamiento BIGINT. En un DW con el DDL v0 instalado se necesita una migración antes de cargar estas llaves. El DDL de creación se prueba en un esquema nuevo.

**Evidencia.** `tests/glue_integracion.py` genera las tablas Iceberg en un catálogo local Hadoop llamado `glue_catalog`, ejecuta los dos jobs y verifica una venta, un pago, la meta mensual y los tres agregados. Requiere Spark 3.5 con Iceberg y una clave HMAC local de prueba. Esta ejecución comprueba transformaciones y contratos de esquema. La integración AWS debe comprobar permisos, ubicaciones S3 y publicación en el catálogo de Athena.


## Corte mensual de metas para Step Functions

Pasar siempre el CSV completo en `--metas`. El estado que inicia Gold debe enviar la fecha de negocio del lote como `--fecha-corte`. Para el acumulado hasta julio usar `2026-07-31`; para agosto, `2026-08-31`. Al repetir un lote, reutilizar su corte. Gold conserva los meses anteriores y el mes del corte con su meta mensual completa. Una meta del período incluido requiere una tienda existente en Silver.

Para septiembre, primero incorporar las novedades de tiendas a través de Bronze y Silver. La fila 2 de `NOVEDADES_TIENDAS_SEP2026.csv` registra a BOG025 (Ceiba Súper Marsella) con apertura el 5 de septiembre. Verificar su presencia en Silver antes de correr Gold con `2026-09-30`. Su meta esperada para septiembre es 38.600.000 COP. La prueba de agosto usa el catálogo completo y el Silver real de julio y agosto. El procesamiento integral del lote 3 queda para su integración.

## Carga de Gold a Neon y consulta para la API

Después de un Gold exitoso, ejecutar `jobs/load_serving.py` en Glue 5.0 con `--gold` apuntando a esa instantánea completa y `--secret-name` al secreto del proyecto Neon DW. Usar la conexión directa con TLS y las propiedades host, port, dbname, username y password. El rol necesita lectura S3 del Gold y acceso al secreto. Crear primero las tablas con 001_esquema_dw.sql y otorgar acceso al rol api_ro con 002_rol_solo_lectura.sql. La cuenta de carga necesita TRUNCATE e INSERT sobre las 12 tablas. La carga reemplaza las tablas juntas en una transacción y conserva los permisos.

Se probó dos veces con el Gold real al 31 de agosto en una base aislada PostgreSQL 16. Ventas diarias quedó en 120.693 filas y 12.132.753.517,29 COP. La base local ocupó 76 MB. Para Aura, sql/dw/kpi_venta_diaria.sql recibe fecha y código de tienda. Con 2026-08-01 y BOG001 se esperan 1.840.212,39 COP. Se verificó la consulta con el rol api_ro y se contrastó el importe con el Parquet de Gold.

## Consultas por canal y marca para Aura

La instantánea actual de serving tiene 15 tablas. Aplicar el DDL actualizado antes de la nueva carga y conceder SELECT sobre las tablas nuevas al rol de la API con el script de permisos. Las tres tablas adicionales permiten filtrar por período, zona, departamento, formato y canal usando las dimensiones fecha, tienda y canal.

| Tabla | Grano | Uso |
|---|---|---|
| dw.agg_marcas_dia | Fecha, tienda, canal, marca e indicador de marca propia | Ranking por SUM(valor_neto) y participación de marca propia sobre el total filtrado |
| dw.agg_tickets_hora_canal | Fecha, hora, tienda y canal | Ventas por hora, número de facturas, ticket promedio y unidades por ticket |
| dw.agg_pagos_dia_canal | Fecha, tienda, canal y medio de pago | Total, cantidad y distribución de pagos por canal |

Cada tabla representa los mismos negocios desde una perspectiva diferente. Consultar cada agregado por separado. Para el ticket usar SUM(valor_neto) / NULLIF(SUM(numero_facturas), 0) después de aplicar los filtros.
