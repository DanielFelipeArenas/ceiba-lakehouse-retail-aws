# xlsx_to_csv — Ceiba

Lambda de invocación directa (handler.lambda_handler; Python 3.12). No requiere eventos S3 automáticos. Recibe un catálogo permitido por invocación. Las rutas y el bucket se configuran mediante variables de entorno; no recibe rutas arbitrarias del evento.

## Pruebas locales

Desde la raíz del repositorio, en PowerShell:

```powershell
python -m venv lambdas/xlsx_to_csv/.venv
.\lambdas\xlsx_to_csv\.venv\Scripts\python.exe -m pip install -r lambdas/xlsx_to_csv/requirements.txt
cd lambdas/xlsx_to_csv
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las hojas de prueba son sintéticas y S3 se simula. No se usan credenciales, no se publica nada en AWS. Las reglas de encabezados, hojas y conteos provienen del conversor original; actualizar esas reglas explícitamente si cambian los catálogos. Las metas duplicadas ahora se rechazan; antes solo se registraban advertencias. Los valores vacíos de metas permanecen vacíos.

## Contrato de ejecución

Variables de entorno (ejemplos, no valores fijos):

- `CATALOG_BUCKET=ceibaproject`
- `CATALOG_SOURCE_PREFIX=landing/catalogos`
- `CATALOG_DESTINATION_PREFIX=landing/catalogos/csv`
- `CATALOG_DESTINATION_LAYOUT=flat` (actual) o `by_schema` (tras coordinar la migración).

Evento de prueba segura:

```json
{"catalog":"divipola_geografia.xlsx","dry_run":true}
```

También se admiten `festivos_colombia.xlsx` y `metas_venta.xlsx`. `dry_run` es verdadero por defecto. Se devuelve conteo, columnas, rutas y SHA-256 del CSV convertido. `dry_run=false` crea únicamente un objeto que aún no exista; un CSV idéntico es `unchanged`; uno distinto se rechaza. No borra archivos. El límite del objeto leído es 10 MiB, suficiente para los catálogos esperados (verificar tamaños reales antes del despliegue).

El rol de ejecución necesita CloudWatch Logs, `s3:GetObject` sobre los tres XLSX y los CSV de destino (para comprobar una repetición), y `s3:PutObject` restringido a los CSV de destino; no se requiere `DeleteObject`. El despliegue y el rol deben acordarse con Javier. No hay Terraform, trigger ni CI/CD nuevos en esta entrega. Empaquetar dependencias junto a `handler.py` y `converter.py` antes de desplegar. No añadir el entorno virtual ni paquetes generados al repositorio.
