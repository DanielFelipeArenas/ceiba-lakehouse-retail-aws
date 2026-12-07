
# Ceiba KPI API

API de indicadores comerciales desarrollada en Python
para AWS Lambda y Amazon API Gateway.

## Requisitos

- Python 3.12
- pip
- Terraform para el despliegue

## Preparación del entorno

Desde la raíz del repositorio, en Windows:

```cmd
py -3.12 -m venv api\.venv
api\.venv\Scripts\activate
python -m pip install -r api\requirements-dev.txt
```

## Pruebas automatizadas

```cmd
python -m pytest api/tests/test_routes.py -v
```

Las pruebas unitarias utilizan datos simulados y no
requieren una conexión a AWS ni a Neon.

## Generación del paquete Lambda

Antes de ejecutar Terraform, generar el paquete:

```cmd
python api\build_lambda.py
```

El archivo generado se encuentra en:

`api/build/api_kpis.zip`

El paquete contiene el código Python, las consultas SQL
y las dependencias compatibles con Linux x86_64
y Python 3.12.

El directorio build no se versiona en Git.

## Observabilidad

La API utiliza la biblioteca logging de Python.
En AWS Lambda, los registros de ejecución se pueden
consultar mediante Amazon CloudWatch Logs.

## Seguridad

Las credenciales de Neon se obtienen en tiempo de
ejecución mediante AWS Secrets Manager.

La conexión utiliza TLS y acceso de solo lectura.

## Disponibilidad de datos y publicación

La API consulta `dw.control_publicacion.fecha_corte` y los extremos de fechas de
`dw.agg_tickets_hora_canal` en la misma transacción de solo lectura que los KPI.
El límite final es el menor entre la última fecha de ventas y el corte publicado.
Las transacciones usan `REPEATABLE READ`. La publicación debe estar completa y
conciliada: los extremos no comprueban por sí solos todos los días intermedios.

Las variables `SALES_COVERAGE_START`, `SALES_COVERAGE_END` y
`SCHEDULE_SNAPSHOT_DATE` ya no son utilizadas por el código de la API.
Las banderas `*_DATA_VERIFIED` siguen siendo controles de disponibilidad y no
certifican automáticamente cada lote futuro.

Configuración propuesta para la publicación validada de los lotes 1 y 2,
sujeta a revisión del equipo y pruebas de integración:

```hcl
api_data_settings = {
  CATALOG_DATA_VERIFIED       = "true"
  SALES_DATA_VERIFIED         = "true"
  PAYMENT_DATA_VERIFIED       = "true"
  BRAND_DATA_VERIFIED         = "true"
  TARGET_DATA_VERIFIED        = "true"
  SCHEDULE_DATA_VERIFIED      = "true"
  STORE_ACTIVE_STATUS         = "A"
  STORE_CLOSED_STATUS         = "C"
  SCHEDULE_WEEKDAY_CONVENTION = "iso"
}
```

No habilitar esta configuración antes de desplegar el código actualizado.
Las reglas A/C, ISO y ambas horas nulas como día sin servicio se adoptan a partir
de la evidencia del origen; no existe definición explícita localizada. R se
mantiene desconocido salvo evidencia de cierre por fechas. `open-status` devuelve
`scheduleSnapshotDate` e `isEstimated: true`: no es monitoreo en tiempo real.
Los horarios se seleccionan al corte de Gold, no se certifica su vigencia futura.

## Evidencia y pendientes de integración

- 32 pruebas unitarias aprobadas en Windows/Python 3.12 (4,81 s, según ejecución reportada).
- Corte observado en Neon: 2026-08-31; 608 días con registros de ventas.
- Pendiente: ejecutar las nueve rutas contra Neon/AWS, verificar resultados y latencias.
- Pendiente: permitir que el frontend reconozca la cobertura nueva sin redeploy.
- Pendiente: verificar publicación y conciliación del lote 3 antes de su demostración.
- La base de comparación de las metas (inclusión o no del IVA) no está documentada.
