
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
