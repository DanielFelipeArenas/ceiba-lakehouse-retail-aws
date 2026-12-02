<div align="center">

# Ceiba | Lakehouse Retail en AWS

**De los datos transaccionales a decisiones comerciales basadas en información.**

[![AWS](https://img.shields.io/badge/AWS-Cloud-232F3E?style=flat-square&logo=amazonwebservices&logoColor=white)](https://aws.amazon.com/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Apache Spark](https://img.shields.io/badge/Apache%20Spark-PySpark-E25A1C?style=flat-square&logo=apachespark&logoColor=white)](https://spark.apache.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://neon.com/)
[![Terraform](https://img.shields.io/badge/Terraform-IaC-844FBA?style=flat-square&logo=terraform&logoColor=white)](https://developer.hashicorp.com/terraform)
[![Next.js](https://img.shields.io/badge/Next.js-Dashboard-000000?style=flat-square&logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-1.0.2-6BA539?style=flat-square&logo=openapiinitiative&logoColor=white)](docs/openapi.yaml)

Universidad de Pamplona · Ingeniería de Sistemas

Fundamentos de Computación Paralela y Distribuida · Proyecto final

</div>

---

## Descripción

**Ceiba** es un proyecto de ingeniería de datos y análisis comercial para una cadena ficticia de tiendas en Colombia. Su objetivo es transformar información transaccional y archivos provenientes de fuentes externas en indicadores que permitan analizar las ventas, comparar tiendas, identificar patrones de consumo y evaluar el cumplimiento de metas comerciales.

La solución se diseña bajo una arquitectura **Lakehouse en AWS**, con almacenamiento en Amazon S3, procesamiento distribuido mediante PySpark y AWS Glue, orquestación con AWS Step Functions y un modelo dimensional de consulta en PostgreSQL (Neon). Una API serverless expone los indicadores al tablero gerencial construido con Next.js.

El caso académico parte de una base transaccional de aproximadamente **9 millones de registros**, tres lotes incrementales y catálogos externos. Esta cifra corresponde al volumen indicado en el enunciado del proyecto, no a un conteo certificado de registros procesados.

> **Estado de integración:** al 2 de diciembre de 2026, el tablero, el contrato de la API y los nueve endpoints cuentan con código desarrollado. El paquete de Lambda fue generado y el módulo Terraform de la API fue validado junto con la infraestructura del equipo. El despliegue de Lambda y API Gateway, la comprobación de los agregados en Neon y la conexión del tablero a datos reales permanecen pendientes. Los archivos de los distintos módulos se integran desde las ramas de desarrollo.

## Contenido

- [Funcionalidades](#funcionalidades)
- [Arquitectura general](#arquitectura-general)
- [Fuentes de datos](#fuentes-de-datos)
- [Lakehouse y procesamiento distribuido](#lakehouse-y-procesamiento-distribuido)
- [Modelo dimensional](#modelo-dimensional)
- [API de indicadores](#api-de-indicadores)
- [Tablero gerencial](#tablero-gerencial)
- [Seguridad e infraestructura](#seguridad-e-infraestructura)
- [Tecnologías utilizadas](#tecnologías-utilizadas)
- [Instalación y ejecución](#instalación-y-ejecución)
- [Pruebas y estado del proyecto](#pruebas-y-estado-del-proyecto)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Limitaciones y trabajo futuro](#limitaciones-y-trabajo-futuro)
- [Equipo de desarrollo](#equipo-de-desarrollo)

## Funcionalidades

El producto se organiza alrededor de ocho preguntas de negocio y un catálogo de filtros que permite explorar los indicadores.

| Módulo | Descripción |
|---|---|
| Ventas y ticket | Ventas netas, cantidad de facturas, ticket promedio y unidades por ticket. |
| Ranking de tiendas | Comparación de ventas por establecimiento y por metro cuadrado de área comercial. |
| Canales y medios de pago | Distribución de ventas por canal y departamento; montos por medio de pago. |
| Cumplimiento de metas | Comparación de las ventas reales con las metas mensuales por tienda. |
| Mapa de ventas | Distribución geográfica por departamento, municipio o zona comercial. |
| Productos | Categorías y marcas con mayores ventas, y participación de la marca propia. |
| Día y hora | Identificación de franjas de mayor actividad, diferenciando días festivos y no festivos. |
| Tiendas abiertas | Estado de apertura calculado a partir del horario semanal vigente y la información operativa disponible. |
| Filtros dinámicos | Periodo, zona, departamento, formato de tienda y canal, cuando corresponda al indicador. |

Las metas mensuales no se desagregan por canal. El estado de apertura es independiente del periodo de ventas y del canal seleccionado.

## Arquitectura general

La arquitectura objetivo separa la ingesta, el procesamiento, la consulta analítica y la presentación de resultados. Los servicios gestionados distribuyen las responsabilidades sin requerir un servidor de aplicación dedicado.

```mermaid
flowchart LR
    subgraph Sources[Fuentes de datos]
        OLTP[(Neon PostgreSQL OLTP)]
        DRIVE[Google Drive: lotes y catálogos]
    end
    subgraph Lake[Lakehouse en Amazon S3]
        L[Landing] --> B[Bronze]
        B --> S[Silver]
        S --> G[Gold]
    end
    OLTP --> L
    DRIVE --> L
    SF[AWS Step Functions] -. Orquestación .-> GLUE[AWS Glue / PySpark]
    GLUE -. Procesamiento .-> B
    GLUE -. Procesamiento .-> S
    GLUE -. Procesamiento .-> G
    C[AWS Glue Data Catalog] -. Metadatos .-> Lake
    Lake -. Consultas de validación .-> A[Amazon Athena]
    G --> DW[(Neon PostgreSQL dw)]
    U[Gerente / navegador] --> WEB[Next.js / Vercel]
    WEB --> API[API Gateway HTTP API]
    API --> FN[AWS Lambda api_kpis]
    FN -->|SQL parametrizado y TLS| DW
    SM[AWS Secrets Manager] -. Credenciales .-> FN
    SM -. Credenciales .-> GLUE
    FN -. Registros .-> CW[Amazon CloudWatch]
```

**Flujo de información:** los datos llegan a S3, se procesan mediante las capas del Lakehouse y se consolidan en el modelo analítico. La API consulta exclusivamente la capa de servicio `dw` en Neon; Athena se utiliza para análisis y validación de datos del Lakehouse, no como base de consulta de la API del tablero.

El diagrama representa la arquitectura prevista de extremo a extremo; no implica que todos los servicios se encuentren desplegados actualmente.

## Fuentes de datos

| Fuente | Formato de entrada | Propósito |
|---|---|---|
| Base transaccional retail | `.pgdump` restaurado en Neon | Ingesta histórica de datos operacionales. |
| Lotes incrementales | CSV / JSON | Incorporación de nuevos registros por lote. |
| DIVIPOLA | Excel, convertido a CSV | Normalización de información geográfica. |
| Festivos de Colombia | Excel, convertido a CSV | Identificación de días festivos en el calendario. |
| Metas de venta | Excel, convertido a CSV | Objetivos comerciales mensuales por tienda. |

Los archivos originales se conservan en Landing. Las fuentes y los lotes se identifican durante la ingesta para mantener la trazabilidad del procesamiento.

## Lakehouse y procesamiento distribuido

### 1. Capas de almacenamiento

| Capa | Responsabilidad | Formato y particiones previstas |
|---|---|---|
| **Landing** | Conservar los archivos tal como llegan. | Original; `fuente`, `fecha_ingesta`. |
| **Bronze** | Convertir datos a Parquet e incorporar metadatos de control. | Parquet; `fuente`, `lote`. |
| **Silver** | Tipar, normalizar, deduplicar y enriquecer con catálogos. | Parquet; `anio`, `mes`. |
| **Gold** | Construir el modelo dimensional y los agregados de negocio. | Parquet; `anio`, `mes`. |

Columnas de control exigidas en Bronze:

| Columna | Propósito |
|---|---|
| `_origen` | Distinguir datos de Neon y archivos. |
| `_fuente` | Identificar la tabla o el archivo de procedencia. |
| `_lote` | Identificar el lote de procesamiento. |
| `_fecha_ingesta` | Registrar el momento de incorporación del dato. |
| `_hash_registro` | Facilitar el control y la identificación de registros. |

### 2. Procesamiento con AWS Glue y PySpark

Los jobs de ETL contemplan la lectura, transformación y escritura de conjuntos de datos mediante DataFrames de Spark. La distribución del procesamiento permite ejecutar operaciones sobre particiones de datos en distintos trabajadores, en lugar de concentrar todo el trabajo en un único proceso local.

Las transformaciones previstas incluyen conversión a Parquet, normalización de tipos, deduplicación, cruces con DIVIPOLA, anonimización del documento del cliente y generación de dimensiones y agregados.

Las reglas definitivas de deduplicación, los conteos por capa y las evidencias de ejecución deben mantenerse documentados por el equipo de procesamiento.

### 3. Orquestación y control de lotes

AWS Step Functions coordina la ejecución de las etapas de procesamiento. El diseño contempla control de lotes mediante DynamoDB (`etl_control`) y consulta de resultados en Athena.

```mermaid
flowchart TD
    A[Iniciar procesamiento de un lote] --> B[Identificar y registrar lote]
    B --> C[Ingesta en Landing]
    C --> D[Transformación a Bronze]
    D --> E[Limpieza y normalización en Silver]
    E --> F[Modelo estrella en Gold]
    F --> G[Carga a Neon dw]
    G --> H[Validación de disponibilidad]
    H --> I[Datos disponibles para la API]
    D -. Error .-> X[Registrar fallo y revisar ejecución]
    E -. Error .-> X
    F -. Error .-> X
    G -. Error .-> X
```

Este flujo describe las responsabilidades de la orquestación. La definición final de la máquina de estados y las pruebas de reprocesamiento deben verificarse contra los archivos y las ejecuciones del pipeline.

## Modelo dimensional

El modelo analítico utiliza un esquema estrella con llaves sustitutas, dimensiones descriptivas y tablas de hechos o agregados. La base transaccional de origen y la base de consulta analítica tienen responsabilidades separadas.

La API consulta el esquema `dw` de Neon, que contiene una selección de dimensiones y agregados de Gold. Las tablas transaccionales detalladas de ventas y pagos permanecen en Gold/S3 según el diseño del esquema de servicio.

### Dimensiones del esquema de servicio

| Tabla | Información |
|---|---|
| `dw.dim_fecha` | Fecha, calendario, semanas, días festivos y fines de semana. |
| `dw.dim_hora` | Hora del día y franja horaria. |
| `dw.dim_tienda` | Tienda, formato, estado, área y ubicación geográfica. |
| `dw.dim_tienda_horario` | Horario semanal vigente por tienda y día. |
| `dw.dim_canal` | Catálogo de canales de venta. |
| `dw.dim_medio_pago` | Catálogo de medios de pago. |
| `dw.dim_producto` | SKU, categorías, marcas y atributos de producto. |
| `dw.dim_cliente` | Identificador anonimizado y atributos autorizados del cliente. |

### Hechos y agregados del esquema de servicio

El **grano** indica qué representa una fila de cada tabla y permite evitar duplicaciones al calcular indicadores.

| Tabla | Grano |
|---|---|
| `dw.fact_metas` | Mes y tienda (fecha correspondiente al primer día del mes). |
| `dw.agg_ventas_dia` | Fecha, tienda, canal y categoría. |
| `dw.agg_ventas_hora` | Fecha, hora y tienda. |
| `dw.agg_tickets_hora_canal` | Fecha, hora, tienda y canal. |
| `dw.agg_pagos_dia` | Fecha, tienda y medio de pago. |
| `dw.agg_pagos_dia_canal` | Fecha, tienda, canal y medio de pago. |
| `dw.agg_marcas_dia` | Fecha, tienda, canal, marca e indicador de marca propia. |

```mermaid
flowchart LR
    F[dim_fecha] --> T[agg_tickets_hora_canal]
    H[dim_hora] --> T
    S[dim_tienda] --> T
    C[dim_canal] --> T
    F --> V[agg_ventas_dia]
    S --> V
    C --> V
    F --> M[fact_metas]
    S --> M
    F --> P[agg_pagos_dia_canal]
    S --> P
    C --> P
    MP[dim_medio_pago] --> P
    F --> B[agg_marcas_dia]
    S --> B
    C --> B
    S --> SH[dim_tienda_horario]
```

El diagrama resume las relaciones relevantes para los indicadores de la API; no sustituye el DDL completo del modelo.

## API de indicadores

La API se implementa en Python mediante una única función AWS Lambda (`ceiba-api-kpis`), invocada por API Gateway HTTP API. Las consultas SQL están separadas del código Python, utilizan parámetros y se ejecutan en PostgreSQL con un usuario de solo lectura.

El contrato de referencia es **OpenAPI 1.0.2**: [`docs/openapi.yaml`](docs/openapi.yaml).

### Endpoints

| Método | Ruta | Funcionalidad |
|---|---|---|
| GET | `/v1/kpis/sales-summary` | Resumen de ventas y ticket. |
| GET | `/v1/kpis/store-ranking` | Ranking de establecimientos. |
| GET | `/v1/kpis/sales-mix` | Ventas por canal y medios de pago. |
| GET | `/v1/kpis/sales-targets` | Cumplimiento de metas mensuales. |
| GET | `/v1/kpis/sales-map` | Ventas por agrupación geográfica. |
| GET | `/v1/kpis/products` | Categorías, marcas y marca propia. |
| GET | `/v1/kpis/sales-by-time` | Ventas por día, hora y tipo de día. |
| GET | `/v1/stores/open-status` | Estado de apertura de establecimientos. |
| GET | `/v1/kpis/filter-options` | Catálogos de filtros disponibles. |

### Parámetros y reglas de consulta

| Parámetro | Uso |
|---|---|
| `startDate`, `endDate` | Periodo inclusivo en formato `YYYY-MM-DD` para consultas de ventas. |
| `departmentId` | Código de departamento de dos dígitos. |
| `zoneId` | Código de zona comercial. |
| `storeFormat` | Formato de tienda. |
| `channelId` | Código de canal, en indicadores que lo admiten. |
| `month` | Mes de las metas, en formato `YYYY-MM`. |
| `sortBy`, `limit` | Orden y límite de resultados en los endpoints correspondientes. |
| `groupBy` | Agrupación por departamento, municipio o zona. |
| `storeId`, `dayType`, `asOf` | Parámetros específicos de consultas horarias o de apertura, según el contrato. |

Los filtros opcionales se omiten cuando no se desea restringir el resultado. No se envía `all`. Los códigos se conservan como cadenas, incluyendo sus ceros iniciales. Las fechas y horarios de negocio corresponden a Colombia (`America/Bogota`).

### Cálculo de indicadores

| Indicador | Cálculo |
|---|---|
| Ventas netas | Suma de `valor_neto`. |
| Número de facturas | Suma de `numero_facturas` en agregados con grano no superpuesto. |
| Ticket promedio | Ventas netas / número de facturas. |
| Unidades por ticket | Unidades vendidas / número de facturas. |
| Ventas por m² | Ventas netas / área de venta positiva. |
| Cumplimiento | Ventas netas / meta mensual positiva × 100. |
| Participación de marca propia | Ventas netas de marca propia / ventas netas de todas las marcas × 100. |

Los cocientes sin denominador válido se representan con `null`. El conteo de facturas requiere verificar que el ETL no cuente la misma factura en varias particiones. Las ventas y los medios de pago se agregan de forma independiente para evitar multiplicar registros.

### Ejemplo de solicitud

```http
GET /v1/kpis/sales-summary?startDate=2026-06-01&endDate=2026-06-30&departmentId=15
```

Ejemplo ilustrativo de una respuesta `200 OK` (no corresponde a una consulta real en AWS):

```json
{
  "data": {
    "currency": "COP",
    "hasData": true,
    "netSales": 13000000,
    "invoiceCount": 260,
    "averageTicket": 50000,
    "unitsPerTicket": 2.4
  }
}
```

### Manejo de errores

| Código | Significado |
|---|---|
| `200` | Consulta exitosa, incluso si una selección válida y verificada no tiene actividad. |
| `400` | Parámetros inválidos, duplicados o no admitidos. |
| `404` | Ruta no encontrada. |
| `429` | Límite de peticiones alcanzado. |
| `500` | Error interno. |
| `503` | Datos requeridos o servicio no disponibles, o verificación pendiente. |

Ejemplo de respuesta cuando los datos todavía no están verificados:

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Required data or service is unavailable"
  }
}
```

La API no utiliza datos de demostración como sustituto de resultados reales. Los controles de disponibilidad deben activarse únicamente cuando se confirme la carga y calidad de los conjuntos de datos correspondientes.

## Tablero gerencial

La interfaz se desarrolla con Next.js, React y CSS Modules, con textos en español y componentes para indicadores, gráficos, tablas comparativas, mapa geográfico y mapa de calor horario.

El tablero reúne los ocho grupos de indicadores en una experiencia de consulta orientada a la toma de decisiones. El diseño contempla filtros, adaptación a diferentes pantallas y estados de carga, error y ausencia de datos.

### Vistas del tablero

<!-- Capturas del prototipo. Conservar estos enlaces cuando las imágenes se integren al main. -->

<p align="center">
  <img src="docs/images/dashboard-design-01.png" alt="Ceiba: captura del prototipo del tablero, vista 1" width="95%">
</p>

<p align="center">
  <img src="docs/images/dashboard-design-02.png" alt="Ceiba: captura del prototipo del tablero, vista 2" width="95%">
</p>

<p align="center">
  <img src="docs/images/dashboard-design-03.png" alt="Ceiba: captura del prototipo del tablero, vista 3" width="95%">
</p>

> Las capturas corresponden al prototipo de interfaz. Los datos de demostración no certifican que el tablero esté conectado a la API desplegada ni al modelo analítico real.

El alojamiento previsto para el frontend es Vercel. La URL definitiva se documentará cuando el despliegue y la integración estén verificados.

## Seguridad e infraestructura.

### Seguridad del dato

| Componente | Protección prevista |
|---|---|
| Navegador y API Gateway | HTTPS y CORS limitado al origen autorizado del tablero. |
| API Gateway y Lambda | Permisos explícitos de invocación por ruta y método. |
| Lambda y Neon | TLS (`sslmode=require`), transacciones de lectura y usuario PostgreSQL de solo lectura. |
| Credenciales | AWS Secrets Manager; recuperación en tiempo de ejecución. |
| Amazon S3 | Bloqueo de acceso público y cifrado SSE-S3 según los requisitos del proyecto. |
| Identidad de servicios | Roles IAM separados y permisos limitados a las necesidades de cada componente. |
| Datos personales | Anonimización del documento del cliente antes de Gold; la API expone indicadores agregados. |

CORS no equivale a autenticación. La API pública está destinada a datos comerciales agregados, sin exponer información personal ni credenciales.

### Infraestructura como código

Terraform centraliza la definición de la infraestructura y permite mantener una configuración reproducible. La región predeterminada del equipo es `us-east-2` (Ohio). El estado se administra de forma remota en S3 con bloqueo de estado; el despliegue debe coordinarse entre los integrantes.

| Módulo | Responsabilidad |
|---|---|
| `security` | Roles IAM y secretos. |
| `catalog` | Catálogo de datos y recursos asociados. |
| `orchestration` | Recursos de coordinación del pipeline. |
| `observability` | Recursos de seguimiento y alertas. |
| `api` | Lambda, API Gateway, rutas, permisos y registros de la API. |

Configuración inicial del módulo `api`:

| Parámetro | Valor configurado |
|---|---|
| Runtime / arquitectura | Python 3.12 / x86_64 |
| Memoria de Lambda | 256 MB |
| Timeout de Lambda | 25 segundos |
| Throttling | 5 peticiones/s; ráfaga de 10 |
| Retención de logs de la API | 7 días |
| CORS de desarrollo | `http://localhost:3000` |

El módulo reutiliza el rol `ceiba-api` y el secreto `ceiba/neon-dw-lectura` del módulo de seguridad. Los valores anteriores corresponden a la configuración Terraform preparada, no a una medición de rendimiento en producción.

### Presupuesto y observabilidad

El enunciado académico establece un presupuesto máximo de **20 USD por equipo**. El diseño contempla alertas presupuestarias, CloudWatch, procesamiento bajo demanda y dimensionamiento moderado de los jobs de Glue. El costo efectivo depende de las ejecuciones, los recursos activos, la región y las condiciones de la cuenta AWS.

El throttling y la retención limitada de logs ayudan a controlar el consumo, pero no garantizan un tope monetario. La eliminación final de los recursos debe coordinarse con el equipo y ajustarse a la evidencia solicitada por el docente.

## Tecnologías utilizadas

| Tecnología | Aplicación en Ceiba |
|---|---|
| Amazon S3 | Almacenamiento del Lakehouse. |
| AWS Glue / Apache Spark / PySpark | Procesamiento distribuido y ETL. |
| Apache Parquet | Formato columnar para datos procesados. |
| AWS Glue Data Catalog | Metadatos y esquema de los conjuntos de datos. |
| Amazon Athena | Consultas SQL y validación de las capas. |
| AWS Step Functions | Orquestación de las etapas del pipeline. |
| Amazon DynamoDB | Control de lotes previsto en la arquitectura. |
| PostgreSQL / Neon | Base de origen y modelo analítico de consulta. |
| AWS Lambda / API Gateway | Exposición serverless de indicadores. |
| Python / Psycopg / Boto3 | Lógica de API, consultas SQL e integración con AWS. |
| AWS IAM / Secrets Manager | Permisos y gestión segura de credenciales. |
| Amazon CloudWatch / AWS Budgets | Observabilidad y seguimiento presupuestario. |
| Terraform | Infraestructura como código. |
| Next.js / React / CSS Modules | Tablero web gerencial. |
| Vercel | Alojamiento previsto para el frontend. |
| OpenAPI / Postman | Contrato y pruebas HTTP de la API. |
| Git / GitHub | Control de versiones y colaboración. |

## Instalación y ejecución

Las siguientes instrucciones corresponden a la estructura integrada del repositorio. Mientras los módulos permanezcan en ramas separadas, se requiere acceder a la rama que contenga los archivos correspondientes.

### Requisitos

- Git y una versión de Node.js compatible con el `package.json` del dashboard.
- Python 3.12 para la API.
- Terraform 1.10 o superior y AWS CLI v2 para la infraestructura.
- Acceso autorizado al proyecto AWS compartido y a Neon para las pruebas de integración.
- Entorno de procesamiento PySpark/Glue conforme a las dependencias del pipeline, si se trabaja en ETL.

### 1. Clonar el repositorio

```bash
git clone https://github.com/DanielFelipeArenas/ceiba-lakehouse-retail-aws.git
cd ceiba-lakehouse-retail-aws
```

### 2. Ejecutar el dashboard localmente

```bash
cd dashboard
npm ci
npm run dev
```

Abrir [http://localhost:3000](http://localhost:3000). El prototipo puede mostrar datos de ejemplo hasta que se complete la integración con la API real.

### 3. Ejecutar el servidor de demostración de la API (opcional)

Desde la raíz del repositorio, en otra terminal:

```bash
node api/localServer.mjs
```

El servidor utiliza datos ilustrativos y expone el resumen de ventas en `http://127.0.0.1:4000/v1/kpis/sales-summary`. No sustituye a los nueve endpoints de Lambda ni requiere credenciales AWS.

### 4. Preparar la API Python y ejecutar pruebas

Desde la raíz:

```bash
cd api
python -m venv .venv
```

En Windows (CMD):

```cmd
.venv\Scripts\activate
```

En Linux/macOS:

```bash
source .venv/bin/activate
```

Instalar dependencias y comprobar las rutas:

```bash
python -m pip install -r requirements.txt
python -m compileall handler.py database.py validators.py responses.py remaining.py
python tests/test_routes.py
```

Con las variables de verificación sin activar, esta prueba espera `503` en las nueve rutas. No necesita acceder a AWS ni consultar Neon.

### 5. Generar el paquete Lambda

Ejemplo desde `api/` con CMD en Windows y un directorio de compilación limpio:

```cmd
mkdir build\lambda
python -m pip install -r requirements.txt --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --implementation cp --python-version 3.12 --only-binary=:all: --target build\lambda --no-compile
copy /Y handler.py build\lambda\
copy /Y database.py build\lambda\
copy /Y validators.py build\lambda\
copy /Y responses.py build\lambda\
copy /Y remaining.py build\lambda\
xcopy queries build\lambda\queries\ /E /I /Y
python -c "import shutil; shutil.make_archive('build/api_kpis', 'zip', 'build/lambda')"
```

El archivo resultante es `api/build/api_kpis.zip`. Debe contener `handler.py` en la raíz del ZIP, las consultas SQL y dependencias binarias compatibles con Linux. El ZIP y el entorno virtual son artefactos locales excluidos del control de versiones. Para actualizar el paquete, utilizar un directorio de compilación limpio, evitando mezclar dependencias antiguas.

### 6. Validar Terraform

Desde la raíz del repositorio integrado, con el paquete Lambda generado:

```bash
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

Estos comandos sirven para la validación de la configuración sin inicializar el backend remoto. No despliegan recursos.

Para el despliegue real, el responsable de infraestructura debe confirmar el perfil AWS, la cuenta, la región y el estado remoto correctos; inicializar el backend compartido; revisar el plan completo; y aprobar los cambios antes de aplicarlos. No se debe ejecutar `apply` o `destroy` desde una copia temporal de validación ni desde una rama incompleta.

### 7. Configuración de datos y conexión real

La configuración `api_allowed_origins` debe incluir el origen exacto del frontend desplegado. La variable `api_data_settings` controla los conjuntos verificados y la cobertura de fechas:

| Configuración | Propósito |
|---|---|
| `SALES_DATA_VERIFIED` | Confirmación de ventas y semántica de facturas. |
| `SALES_COVERAGE_START`, `SALES_COVERAGE_END` | Rango de fechas cuya carga está comprobada. |
| `TARGET_DATA_VERIFIED`, `PAYMENT_DATA_VERIFIED`, `BRAND_DATA_VERIFIED` | Disponibilidad de metas, pagos y marcas. |
| `CATALOG_DATA_VERIFIED` | Disponibilidad del catálogo de filtros. |
| `SCHEDULE_DATA_VERIFIED`, `SCHEDULE_SNAPSHOT_DATE` | Verificación y vigencia del horario semanal. |
| `STORE_ACTIVE_STATUS`, `STORE_CLOSED_STATUS`, `SCHEDULE_WEEKDAY_CONVENTION` | Semántica operativa y convención de días confirmadas por el productor de datos. |

Las banderas están desactivadas por defecto. Solo deben habilitarse después de verificar los datos. El secreto de lectura de Neon debe proporcionar el formato de conexión esperado por `database.py` (propiedad `database_url`). Nunca incluir la cadena de conexión real en Git o en este README.

El módulo Terraform expone `api_endpoint` como salida para configurar la URL base de la API. El adaptador definitivo de Next.js y la configuración de Vercel deben sincronizarse con ese endpoint una vez desplegado.

## Pruebas y estado del proyecto

### Evidencias registradas

| Comprobación | Resultado al 2 de diciembre de 2026 |
|---|---|
| Compilación de módulos Python | Correcta. |
| Petición sin fechas obligatorias | `400 INVALID_REQUEST`. |
| Prueba de rutas con datos no verificados | 9/9 devolvieron `503 SERVICE_UNAVAILABLE`, como se esperaba. |
| Paquete de Lambda | Generado; 12 archivos SQL, 2 binarios `.so` y ningún `.pyd`. |
| Validación Terraform conjunta | `Success! The configuration is valid.` |
| Rol IAM `ceiba-api` | Existencia comprobada en AWS. |
| Secreto `ceiba/neon-dw-lectura` | Existencia comprobada; valor y conexión aún no verificados. |
| Lambda y API Gateway HTTP API | Sin recursos listados en la región `us-east-2` en la consulta realizada. |

Las pruebas 9/9 corresponden a registro de rutas y manejo de indisponibilidad, **no a la certificación de las consultas SQL ni a pruebas de extremo a extremo**. La validación de Terraform verifica la configuración, no el resultado de un despliegue.

### Validaciones pendientes

- Reconciliar conteos y totales de Landing, Bronze, Silver y Gold; documentar resultados de Athena.
- Confirmar la carga completa del esquema `dw`, cobertura temporal, grano y semántica de los agregados.
- Comprobar las credenciales de lectura y los permisos efectivos en PostgreSQL.
- Probar los nueve endpoints con datos reales, filtros, selecciones vacías y parámetros inválidos.
- Validar el flujo Next.js → API Gateway → Lambda → Neon, incluidos CORS y los estados de error.
- Documentar evidencias de orquestación incremental, consumo real y eliminación controlada de recursos.

## Estructura del repositorio

La siguiente estructura resume los directorios principales de los módulos conocidos. Es una vista consolidada de las ramas de trabajo y debe sincronizarse con `main` cuando se complete la integración.

```text
ceiba-lakehouse-retail-aws/
├── .github/
├── config/                       # Configuración del pipeline
├── glue/                         # Procesamiento ETL
├── infra/
│   ├── backend.tf                 # Estado remoto
│   ├── providers.tf
│   ├── main.tf
│   ├── variables.tf
│   ├── outputs.tf
│   ├── api.tf                     # Integración del módulo API
│   └── modules/
│       ├── catalog/
│       ├── observability/
│       ├── orchestration/
│       ├── security/
│       └── api/
│           ├── main.tf
│           ├── variables.tf
│           └── outputs.tf
├── api/
│   ├── handler.py                 # Punto de entrada de Lambda
│   ├── remaining.py               # Endpoints adicionales
│   ├── database.py                # Conexión a Neon
│   ├── validators.py              # Validación de parámetros
│   ├── responses.py               # Respuestas JSON
│   ├── requirements.txt
│   ├── localServer.mjs            # Servidor de demostración
│   ├── queries/                   # 12 consultas SQL
│   └── tests/
│       └── test_routes.py
├── dashboard/                     # Frontend Next.js
├── docs/
│   ├── openapi.yaml
│   └── images/
├── pruebas/
├── tests/
├── pyproject.toml
└── README.md
```

El directorio `.venv/`, los paquetes ZIP generados, los archivos de estado Terraform, las credenciales y la configuración local sensible no deben publicarse.

## Limitaciones y trabajo futuro

- La integridad de los indicadores depende de la calidad, cobertura y consistencia de las fuentes y de las transformaciones ETL.
- El conteo de facturas debe reconciliarse con el origen antes de presentar el ticket promedio como un resultado verificado.
- Las metas son mensuales por tienda y no disponen de una asignación por canal en el modelo actual.
- El mapa utiliza coordenadas representativas de tiendas, no necesariamente centroides geográficos; los valores sin geografía válida se informan por separado.
- Los horarios de apertura se calculan con la instantánea semanal vigente. No se dispone de horarios especiales de festivos ni de consulta histórica o futura de horarios en la versión actual de la API.
- Los controles manuales de disponibilidad son provisionales; pueden evolucionar hacia una verificación automática vinculada al estado del pipeline.
- La integración de las ramas, el despliegue público y la validación de extremo a extremo continúan pendientes de coordinación.

## Equipo de desarrollo

| Integrante | Aportes identificados en el proyecto |
|---|---|
| Aura Lucía Cárdenas | Integración y procesamiento de datos; aportes del módulo de datos. |
| Daniel Felipe Arenas Gómez | Diseño del modelo dimensional y esquema de servicio `dw`. |
| Gonzalo Javier Niño Amaris | Infraestructura AWS, Terraform, seguridad y orquestación. |
| Viviana Marcela Jiménez Rojas | Dashboard, contrato OpenAPI, API de indicadores, módulo Terraform de la API y documentación general. |

Proyecto desarrollado en el marco de la asignatura **Fundamentos de Computación Paralela y Distribuida**, Universidad de Pamplona. Los aportes se gestionan mediante ramas y commits individuales; esta tabla resume las responsabilidades conocidas y puede ajustarse según la distribución final acordada por el equipo.

## Referencias

- [Documentación de Amazon S3](https://docs.aws.amazon.com/s3/)
- [Documentación de AWS Glue](https://docs.aws.amazon.com/glue/)
- [Documentación de Apache Spark](https://spark.apache.org/docs/latest/)
- [Documentación de Amazon Athena](https://docs.aws.amazon.com/athena/)
- [Documentación de AWS Step Functions](https://docs.aws.amazon.com/step-functions/)
- [Documentación de AWS Lambda](https://docs.aws.amazon.com/lambda/)
- [Documentación de API Gateway](https://docs.aws.amazon.com/apigateway/)
- [Documentación de Neon](https://neon.com/docs)
- [Documentación de Terraform](https://developer.hashicorp.com/terraform/docs)
- [Documentación de Next.js](https://nextjs.org/docs)
- [Documentación de OpenAPI](https://spec.openapis.org/oas/v3.0.3)

<!-- Agregar una sección de licencia cuando el equipo haya definido formalmente las condiciones de distribución del repositorio y de los datos. -->

---

<p align="center">
  <strong>Ceiba — De los datos a decisiones que hacen crecer el negocio.</strong>
</p>
