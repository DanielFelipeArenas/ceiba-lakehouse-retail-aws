# Ceiba — contrato de ingesta Glue v2

## Alcance

`glue/extract_neon.py` extrae o valida el histórico en Landing. `glue/to_bronze.py`
lee Parquet, CSV o JSONL, añade metadatos y escribe Parquet con Apache Iceberg.
Ambos reciben argumentos con `getResolvedOptions` y usan `GlueContext.get_logger()`.
No tienen credenciales ni nombres de buckets, bases o lotes de ejecución quemados.
No usan `print()`, no borran ni sobrescriben tablas, ni deduplican las filas.

`config/ingestion_sources.json` v2 conserva las 14 tablas y los lotes 1 y 2;
añade tipos para el hash y zonas horarias de las fuentes. Es compatible con el
script `extract_neon.py` entregado en el paso anterior. No incluye aún catálogos
ni el formato desconocido del lote 3. Los formatos CSV y JSONL se validan contra
el esquema acordado. Los conteos conocidos son controles de esta entrega, no
límites fijos para nuevos lotes. Para el lote 3 se agrega su configuración real.

## Parámetros de ejecución

Terraform define los Glue Jobs, el rol IAM, los catálogos y el almacenamiento.
GitHub Actions deberá validar y publicar scripts y configuración versionados en
S3; Step Functions proporciona argumentos al iniciar los Jobs. No desplegar desde
una rama personal ni disparar una corrida de Glue por cada push sin acordarlo.
Glue 5.0, concurrencia máxima 1, bookmarks deshabilitados; empezar con 2 workers
G.1X según el presupuesto del proyecto. Configurar para Bronze `--datalake-formats`
= `iceberg` y `--conf` =
`spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions`.
Los nombres y rutas de infraestructura son valores de entrada, no constantes de Python.

| Argumento de Glue | Extract Neon | To Bronze |
|---|---|---|
| `--bucket` | Sí | Sí |
| `--landing_prefix` | Sí | Sí |
| `--config_uri` | Sí | Sí |
| `--batch_id` | Sí | Sí |
| `--aws_region` | Sí | Sí |
| `--modo` | Sí | Sí |
| `--source_schema` | Sí | No |
| `--secret_name` | Sí | No |
| `--database` | No | Sí |
| `--bronze_prefix` | No | Sí |
| `--read_mode` | No | Sí |
| `--legacy_database` | No | Solo si `read_mode=legacy` |

`JOB_NAME` lo proporciona Glue. `modo=validar` no escribe datos; `modo=prueba`
procesa el subconjunto indicado por la configuración; `modo=completo` procesa
todas las tablas del lote. `read_mode=landing` lee los originales; `legacy` lee
los lotes mensuales desde el Bronze anterior, conservando ruta y fecha de ingesta.
La ejecución de validación en AWS sí puede generar costos.

## Ejemplo de entrada Step Functions (histórico)

Valores de ejemplo que Javier debe adaptar a Terraform y a la ubicación real del
artefacto versionado de configuración. No ejecutar todavía.

```json
{
  "bucket": "ceibaproject",
  "database": "bronze_v2",
  "batch_id": "base_inicial",
  "landing_prefix": "landing/base_inicial/neon/",
  "bronze_prefix": "bronze/v2/",
  "config_uri": "s3://ceibaproject/config/ingestion_sources.json",
  "aws_region": "us-east-2",
  "modo": "validar",
  "read_mode": "landing"
}
```

Estado JSONPath de ejemplo (integrar en la máquina de estados del equipo):

```json
{
  "Type": "Task",
  "Resource": "arn:aws:states:::glue:startJobRun.sync",
  "Parameters": {
    "JobName": "ceiba-historico-to-bronze",
    "Arguments": {
      "--bucket.$": "$.bucket",
      "--database.$": "$.database",
      "--batch_id.$": "$.batch_id",
      "--landing_prefix.$": "$.landing_prefix",
      "--bronze_prefix.$": "$.bronze_prefix",
      "--config_uri.$": "$.config_uri",
      "--aws_region.$": "$.aws_region",
      "--modo.$": "$.modo",
      "--read_mode.$": "$.read_mode"
    }
  },
  "ResultPath": "$.glue_result",
  "End": true
}
```

Para migrar lotes existentes se usa `read_mode=legacy` y se envía también
`"--legacy_database.$": "$.legacy_database"` dentro de `Arguments` con la base
anterior (`bronze`). Para julio, `batch_id=lote_01` y `landing_prefix=landing/lotes/lote_1/`;
para agosto, `batch_id=lote_02` y `landing_prefix=landing/lotes/lote_2/`.
Para `extract_neon` utilizar los argumentos de su columna de la tabla, con
`source_schema=retail` y el nombre del secreto existente. No pasar contraseñas.

## Metadatos y hash

| Campo requerido | Semántica propuesta |
|---|---|
| `_origen` | URI de origen, igual a `_source_file` |
| `_fuente` | Categoría: neon, lotes; catalogos cuando se incorporen |
| `_lote` | Identificador, igual a `_batch_id` |
| `_fecha_ingesta` | Timestamp UTC, igual a `_ingested_at` |
| `_hash_registro` | SHA-256 del JSON de los campos de negocio en orden fijo y con nulos explícitos |

Las tres columnas anteriores se conservan por compatibilidad. Iceberg usa
particiones de identidad `_fuente` y `_lote`. La disposición de Landing ya
existente no cambia; queda por acordar con Javier la partición de Landing
`fuente/fecha_ingesta` exigida en el documento del proyecto.

Los valores de negocio permanecen como texto. Para el hash solamente, los tipos
conocidos de Neon permiten eliminar ceros decimales no significativos, unificar
booleanos y fechas, y representar instantes válidos en UTC. Los códigos de
negocio, ceros iniciales, texto, nulos y valores inválidos se conservan. Los
valores no reconocidos por las reglas (p. ej., notación exponencial) se mantienen
sin normalizar. Los timestamps de Parquet se representan en UTC con sufijo Z.
Los timestamps con offset de los lotes conservan su instante; si falta offset
se propone `America/Bogota`, sujeto a confirmar el contrato del CSV de julio.
No se convierte una hora de apertura/cierre de tienda a UTC. Felipe debe aprobar
la semántica del hash y confirmar que cubra los duplicados reales; Silver decide
las versiones ganadoras y las equivalencias de datos no previstas por este hash.

## Migración segura y criterios de aceptación

1. Validar localmente código y configuración, incluyendo pruebas Spark en la
   imagen de Glue. Acordar esquema y semántica del hash con Felipe.
2. Javier crea mediante Terraform la base candidata `bronze_v2` y configura la
   publicación de artefactos. No eliminar ni alterar `bronze` ni sus rutas.
3. Verificar rutas de `_source_file` existentes en Athena; migrar los dos lotes
   en modo `legacy` conservando metadatos originales. Si rutas o esquema no
   coinciden, detenerse y revisar. Si se decide reingerir desde Landing, documentar
   que se genera un nuevo timestamp de ingesta.
4. Incorporar `base_inicial` desde los Parquet ya extraídos. No reextraer Neon.
   Validar y probar antes de ejecutar todas las tablas según presupuesto.
5. Conciliar conteos y comprobar metadatos, hashes, particiones y consultas de
   Silver. No cambiar consumidores hasta que Felipe y Javier aprueben.

| Lote | Registros esperados |
|---|---:|
| base_inicial | 3.872.362 |
| lote_01 | 236.279 |
| lote_02 | 235.312 |
| Total | 4.343.953 |

La reejecución de un lote existente comprueba esquema, ruta, conteo y multiconjunto
de campos de negocio/hashes antes de omitir la escritura. No se eliminan duplicados
internos. Los commits son por tabla, no por todo el lote: un fallo puede dejar
algunas tablas procesadas. Se necesita exclusión mutua entre todos los escritores
(Glue y Step Functions/DynamoDB `etl_control`); la concurrencia por Job no basta si
hay varios Jobs sobre el mismo destino. Los datos originales permanecen intactos.

## Pruebas locales

```powershell
python -m unittest discover -s tests -v
python -m compileall glue tests
```

Las pruebas Spark opcionales se omiten si no está instalado PySpark. Deben
realizarse después en la imagen de Glue 5.0. Los tests locales no verifican
permisos IAM, escritura Iceberg en S3, Terraform ni la máquina Step Functions.
No subir dumps, JSONL reales, CSV de clientes, archivos `.env` ni secretos.

## Correcciones pendientes de integración

- GitHub Actions: análisis estático (por ejemplo Ruff T201), pruebas, OIDC,
  publicación versionada, actualización de ScriptLocation vía Terraform/flujo acordado.
- Step Functions: argumentos de ejecución, exclusión de escritores y control de lotes.
- Conversión de XLSX a CSV y esquema de los tres catálogos.
- Validación de API con datos Gold y tablero; skeleton loading, lazy loading según
  necesidad, mapa funcional y distribución de componentes.
