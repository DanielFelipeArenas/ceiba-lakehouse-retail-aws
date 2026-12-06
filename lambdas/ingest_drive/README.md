# ingest_drive

Ingesta de un archivo original por invocacion desde Google Drive a S3 Landing.
No transforma datos ni dispara Glue o Step Functions. El lote y el prefijo de
S3 son configurados por el operador, no por el evento. El nombre de destino
se define en el evento y debe conservar la extension del archivo de origen.

## Pruebas locales (sin AWS ni Drive)

Desde `lambdas/ingest_drive`:

```powershell
python -m unittest discover -s tests -v
```

## Evento de ejemplo (IDs ficticios)

```json
{
  "file_id": "ID_DEL_ARCHIVO_DE_DRIVE",
  "filename": "facturas.csv",
  "dry_run": true
}
```

El modo de prueba descarga y valida tamano y checksum, pero no escribe en S3.
Use `dry_run: false` solo despues de confirmar el destino. Se puede incluir
`resource_key` si Drive requiere la clave de recurso del enlace compartido.
La descarga conserva los bytes originales, verifica MD5 de Drive si esta
presente, calcula SHA-256 y usa escritura condicional en S3. Un objeto
existente con checksum SHA-256 y tamano iguales se trata como ya cargado;
si falta el checksum o difiere, se rechaza sin sobreescribir.

## Configuracion pendiente de despliegue

- `LANDING_BUCKET`: bucket del proyecto.
- `LANDING_PREFIX`: `landing/lotes/lote_3` para el lote de sustentacion.
- `DRIVE_SECRET_ARN`: ARN de un secreto de AWS Secrets Manager con JSON de
  una cuenta de servicio autorizada de Google. Nunca versionar credenciales.
- `MAX_FILE_BYTES`: limite por archivo; por defecto 100 MiB, maximo 400 MiB.
  El espacio temporal de Lambda debe ser suficiente para este limite.
- Python 3.12, x86_64, `handler.lambda_handler`. Paquete con requirements.txt.
- IAM: lectura del secreto especifico, logs y s3:PutObject/s3:GetObject
  limitados al prefijo elegido. Si se usa SSE-KMS, evaluar permisos KMS para
  leer el checksum. No requiere s3:DeleteObject.
- Habilitar Drive API y compartir los archivos con la cuenta de servicio
  como lector; confirmar que el propietario permite descargar. Si la
  organizacion impide compartir con esa cuenta, adaptar la autenticacion
  (OAuth autorizado u otro mecanismo aprobado). No hacer publicos datos
  personales para facilitar el acceso. La cuenta de servicio usa un secreto
  de solo lectura; preferir identidad federada si la infraestructura lo permite.

Acepta archivos CSV, JSON, JSONL y Parquet. No lista carpetas, no descomprime
ZIP, no exporta Google Sheets y no detecta el esquema del lote. Si el archivo
es JSON no JSONL, o usa fechas/columnas nuevas, revisar y adaptar la
configuracion y las capacidades reales de Bronze antes de procesar.

No se ha probado contra Drive ni AWS reales. Las pruebas unitarias usan
respuestas simuladas. Terraform y el ensayo con archivos reales son posteriores.
