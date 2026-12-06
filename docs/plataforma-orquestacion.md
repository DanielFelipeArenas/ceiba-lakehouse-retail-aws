# Plataforma, orquestación y entrega

**Proyecto:** Ceiba Retail Lakehouse en AWS  
**Responsable:** Javier  
**Suplente:** Aura  
**Última actualización:** 4 de diciembre de 2026

Lo verifican Felipe (Terraform, apply y destroy), Aura (Step Functions y `etl_control`) y Viviana (presupuesto, alarmas y registro de corridas).

## 1. Qué hace este módulo

Define mediante Terraform la infraestructura de AWS del proyecto Ceiba, en la región `us-east-2`, controla el presupuesto, establece los mecanismos de seguridad y orquesta el procesamiento de datos por lotes.

La arquitectura permite transformar los datos transaccionales en información analítica para su posterior consulta mediante una API y un tablero de indicadores comerciales.

### Componentes de infraestructura

| Módulo | Recursos y funciones |
|---|---|
| Estado remoto | Bucket `ceiba-tfstate-gjn01`, con versionado, bloqueo de acceso público y bloqueo del estado mediante `use_lockfile`. |
| `observability` | Presupuestos `ceiba-10usd` y `ceiba-20usd`, alertas por correo al 80 % y 100 %, tema SNS `ceiba-alertas` y suscripciones. |
| Almacenamiento | Bucket `ceibaproject`, importado a Terraform, con acceso público bloqueado y `force_destroy = true`. |
| `security` | Roles IAM independientes, políticas de acceso, Secrets Manager y proveedor OIDC para GitHub Actions. |
| `catalog` | Bases de Glue `landing`, `bronze`, `bronze_v2`, `silver` y `gold`. Crawler `ceiba-landing`. |
| `orchestration` | Tabla DynamoDB `etl_control` y máquina de estados `pipeline_retail`. |
| `etl` | Trabajos Glue para Silver, Gold y carga al almacén de datos de Neon. |
| `api_gateway` | API HTTP, endpoint de salud, integración con Lambda y configuración CORS. |
| `api` | Lambda de indicadores comerciales y nueve rutas GET para el tablero. |

### Arquitectura general

El flujo de información comprende las siguientes etapas:

1. Recepción de datos transaccionales y archivos de referencia.
2. Almacenamiento en la capa Landing de Amazon S3.
3. Transformación inicial hacia Bronze.
4. Limpieza y transformación hacia Silver.
5. Consolidación analítica en Gold.
6. Carga de información al esquema `dw` de Neon.
7. Consulta mediante API Gateway y AWS Lambda.
8. Visualización de indicadores mediante el tablero publicado en Vercel.

### Funcionamiento de `pipeline_retail`

La máquina de estados coordina las etapas del procesamiento por lotes.

1. **RegistrarLote:** registra el lote en DynamoDB con estado `EN_PROCESO`, únicamente si no existe o si su estado anterior es `FALLIDO`.
2. **LoteYaProcesado:** evita ejecutar nuevamente un lote previamente registrado cuando no cumple la condición de entrada.
3. **ToBronze:** ejecuta el procesamiento de la capa Bronze.
4. **Silver:** realiza las transformaciones y limpieza de datos.
5. **Gold:** genera las estructuras analíticas.
6. **Serving:** carga los resultados en Neon.
7. **Validación de carga:** comprueba el resultado de las etapas correspondientes.
8. **MarcarCompletado:** registra el procesamiento exitoso.
9. **MarcarFallido:** registra los errores del procesamiento.

Las etapas Silver, Gold y Serving se encuentran integradas. La prueba integral de esta versión del pipeline permanece pendiente de coordinación con el equipo.

### Control de idempotencia

La tabla DynamoDB `etl_control` utiliza `lote_id` como clave principal y permite controlar los estados:

- `EN_PROCESO`.
- `COMPLETADO`.
- `FALLIDO`.

Este mecanismo evita que una ejecución duplicada vuelva a procesar un lote registrado como completado.

## 2. Decisiones tomadas

- Utilizar un único bucket S3 con prefijos para las diferentes capas del Lakehouse.
- Importar los recursos existentes a Terraform en lugar de recrearlos y arriesgar la pérdida de datos.
- Mantener el estado remoto fuera del ciclo de destrucción de la infraestructura principal.
- Utilizar roles IAM independientes para Glue, Lambda, Step Functions y la API.
- Limitar el rol `ceiba-api` al acceso al secreto de lectura de Neon y a la escritura de registros.
- Administrar los valores de los secretos directamente en AWS Secrets Manager, sin almacenarlos en GitHub ni en el estado de Terraform.
- Utilizar OIDC para la publicación de artefactos desde GitHub Actions, evitando credenciales permanentes de AWS en el repositorio.
- Versionar los artefactos ETL mediante identificadores de commits.
- Centralizar los despliegues de infraestructura desde una versión revisada de `main`.
- Mantener los indicadores comerciales no verificados deshabilitados.
- Configurar CORS únicamente para los orígenes previstos del tablero.
- Excluir los créditos del cálculo de los presupuestos para controlar el consumo real.

### Seguridad y secretos

| Secreto | Función | Estado al 4 de diciembre |
|---|---|---|
| `ceiba/neon-origen` | Conexión con la base transaccional | Versión activa |
| `ceiba/neon-dw` | Conexión con el almacén de datos | Versión activa |
| `ceiba/hmac-documento` | Protección de identificadores | Versión activa |
| `ceiba/neon-dw-lectura` | Acceso de solo lectura para la API | Pendiente de credenciales |
| `ceiba/neon/postgresql` | Secreto adicional existente | Versión activa |

La existencia de una versión activa no garantiza por sí sola que las credenciales sean válidas.

El usuario de solo lectura `api_ro` debe ser creado en Neon con los permisos correspondientes sobre el esquema `dw`.

### Integración continua

GitHub Actions publica los artefactos de Glue en S3 mediante el rol `ceiba-github-glue-publisher`.

El acceso está limitado al repositorio autorizado, la rama `main` y el prefijo de publicación de artefactos.

La versión ETL desplegada el 4 de diciembre corresponde al commit:

`a0bdef36f2f681012c85404f17ccf33e783016a1`

## 3. Cómo se ejecuta

### Requisitos

- Terraform 1.10 o superior.
- AWS CLI.
- Git.
- Sesión de AWS iniciada mediante `aws login`.
- Región de trabajo `us-east-2`.
- Artefactos ETL publicados en S3.
- Paquete de Lambda correspondiente a la versión que se desea desplegar.

### Estado remoto

El bucket de estado se creó inicialmente mediante los siguientes comandos. No deben repetirse mientras el bucket exista.

```bash
aws s3api create-bucket --bucket ceiba-tfstate-gjn01 --region us-east-2 --create-bucket-configuration LocationConstraint=us-east-2

aws s3api put-bucket-versioning --bucket ceiba-tfstate-gjn01 --versioning-configuration Status=Enabled

aws s3api put-public-access-block --bucket ceiba-tfstate-gjn01 --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

### Variables locales

Cada integrante configura su archivo `infra/terraform.tfvars`, excluido del control de versiones.

Ejemplo de configuración utilizada para el despliegue del 4 de diciembre:

```hcl
alert_emails = ["correo1@ejemplo.com", "correo2@ejemplo.com"]

etl_artifact_prefix = "artifacts/glue/releases/a0bdef36f2f681012c85404f17ccf33e783016a1"

api_data_settings = {
  SALES_COVERAGE_START  = "2025-01-01"
  SALES_COVERAGE_END    = "2026-08-31"
  CATALOG_DATA_VERIFIED = "true"
  SALES_DATA_VERIFIED   = "false"
  PAYMENT_DATA_VERIFIED = "false"
  BRAND_DATA_VERIFIED   = "false"
  TARGET_DATA_VERIFIED  = "false"
  SCHEDULE_DATA_VERIFIED = "false"
}
```

Las fechas de cobertura y el estado de los catálogos fueron proporcionados por la responsable de la API. Los demás indicadores permanecen pendientes de validación.

### Procedimiento de despliegue

Desde la carpeta `infra`:

```bash
terraform init
terraform validate
terraform plan -out=ceiba_deploy.tfplan
terraform show -no-color ceiba_deploy.tfplan
```

Antes de aplicar:

- Revisar todos los recursos que serán creados, modificados o destruidos.
- Coordinar el despliegue con los demás integrantes.
- Comprobar que no existan ejecuciones activas que puedan verse afectadas.
- Verificar la disponibilidad de los artefactos correspondientes.

Aplicar exclusivamente el plan revisado:

```bash
terraform apply "ceiba_deploy.tfplan"
```

Los archivos temporales del plan deben eliminarse después de su utilización y nunca subirse al repositorio.

Si la sesión de AWS expira, se debe ejecutar nuevamente `aws login`.

## 4. Cómo se comprueba

### Infraestructura

- Ejecutar `terraform validate`.
- Revisar el plan antes de aplicar.
- Comprobar los recursos administrados mediante `terraform state list`.
- Verificar que las configuraciones desplegadas correspondan a las versiones previstas.

### Idempotencia

La prueba realizada con el lote `base_inicial` registrado como `COMPLETADO` terminó exitosamente en `LoteYaProcesado`, sin iniciar trabajos de Glue.

### Configuración ETL

| Trabajo | Glue | Trabajadores | Tipo |
|---|---|---:|---|
| `ceiba-to-silver` | 5.0 | 2 | G.1X |
| `ceiba-to-gold` | 5.0 | 2 | G.1X |
| `ceiba-load-serving` | 5.0 | 2 | G.1X |

Los tres trabajos fueron verificados después del despliegue y apuntan a la versión de artefactos seleccionada.

Esta comprobación valida la configuración, no el resultado de una ejecución integral.

### API Gateway y CORS

Endpoint base:

`https://6wmrppuc23.execute-api.us-east-2.amazonaws.com`

Pruebas realizadas:

| Prueba | Resultado |
|---|---|
| GET `/salud` | HTTP 200 OK |
| OPTIONS desde Vercel | HTTP 204 |
| OPTIONS desde localhost | HTTP 204 |
| Métodos permitidos | GET y OPTIONS |
| GET `/v1/kpis/filter-options` | HTTP 503 |

Orígenes CORS autorizados:

- `http://localhost:3000`
- `https://ceiba-sales-dashboard.vercel.app`

El error 503 fue investigado mediante CloudWatch Logs. Se identificó un `ResourceNotFoundException` y se comprobó que el secreto de lectura de Neon no tiene una versión activa.

CORS funciona correctamente. La conexión de la API con los datos reales permanece pendiente.

CORS no sustituye un mecanismo de autenticación o autorización.

### Observabilidad

CloudWatch permite consultar los registros de ejecución de Lambda y diagnosticar errores.

SNS permite enviar notificaciones al equipo. El 4 de diciembre se realizó una publicación de prueba y se confirmó la recepción del correo por parte del responsable de infraestructura.

La suscripción de Felipe permanece pendiente de confirmación.

### Presupuestos

| Presupuesto mensual | Alerta al 80 % | Alerta al 100 % |
|---|---:|---:|
| 10 USD | 8 USD | 10 USD |
| 20 USD | 16 USD | 20 USD |

Consumo registrado el 4 de diciembre: **0,773 USD**.

Las cuatro condiciones de alerta fueron consultadas y se encontraban en estado `OK`. Se verificaron los destinatarios de las alertas del 80 %.

Los presupuestos notifican el consumo, pero no detienen automáticamente los servicios.

## 5. Evidencia

### Implementación inicial

| Entrega | Resultado |
|---|---|
| Observabilidad | 4 recursos agregados. |
| Seguridad | 10 recursos agregados. |
| Almacenamiento y catálogo | Recursos importados y catálogo configurado. |
| Orquestación | Tabla DynamoDB y máquina de estados creadas. |
| Secreto HMAC y `bronze_v2` | 2 recursos agregados y 1 modificado. |
| Rol de la API | 4 recursos agregados. |
| Idempotencia | Ejecución exitosa en 0,144 segundos y 4 transiciones, sin lanzar Glue. |

### Despliegue del 4 de diciembre de 2026

Se integraron los cambios de infraestructura, ETL y API del equipo. Se actualizó la configuración CORS para permitir la comunicación con el tablero publicado en Vercel.

Resultado del plan:

```text
Plan: 1 to add, 5 to change, 0 to destroy.
```

Resultado del despliegue:

```text
Apply complete! Resources: 1 added, 5 changed, 0 destroyed.
```

| Recurso | Acción |
|---|---|
| Lambda de indicadores | Actualización de variables de entorno. |
| API Gateway | Actualización de CORS. |
| Glue Silver | Actualización de artefactos. |
| Glue Gold | Actualización de artefactos. |
| Glue Serving | Actualización de artefactos. |
| SNS | Creación de una suscripción adicional. |

No se destruyeron recursos.

### Evidencias de funcionamiento

| Comprobación | Resultado |
|---|---|
| Validación de Terraform | Exitosa |
| Despliegue de infraestructura | Exitoso |
| Endpoint de salud | HTTP 200 |
| CORS Vercel | HTTP 204 |
| CORS localhost | HTTP 204 |
| Configuración Glue | Verificada |
| CloudWatch Logs | Consultados correctamente |
| Publicación SNS | Exitosa |
| Recepción del correo SNS | Confirmada |
| Presupuestos | Verificados |
| Repositorio después del despliegue | Sin cambios locales pendientes |

### Evidencias gráficas

Capturas previstas para la documentación y sustentación:

- Grafo de Step Functions.
- Ejecución de la prueba de idempotencia.
- Resultado del despliegue de Terraform.
- Pruebas de API Gateway y CORS.
- Configuración de los trabajos Glue.
- Presupuestos de AWS.
- Recepción de la notificación SNS.

Las capturas deben ocultar números de cuenta, correos personales, credenciales y otros datos sensibles antes de publicarse.

## 6. Pendientes y riesgos

### Actividades pendientes

| Actividad | Responsable | Estado |
|---|---|---|
| Corrección y limpieza de Neon | Felipe | En proceso |
| Creación del usuario `api_ro` | Felipe | Pendiente |
| Configuración del secreto de lectura | Javier y Felipe | Pendiente |
| Pruebas de endpoints con datos reales | Viviana y Javier | Pendiente |
| Validación de indicadores comerciales | Felipe y Viviana | Pendiente |
| Confirmación de suscripción SNS | Felipe | Pendiente |
| Prueba integral del pipeline | Equipo | Pendiente |
| Destrucción final de infraestructura | Javier y equipo | Después de la sustentación |

### Riesgos y medidas de control

- **Datos en Neon:** no ejecutar cargas mientras se realizan correcciones en el almacén de datos.
- **Artefactos ETL:** la versión desplegada está publicada y configurada, pero falta la validación funcional integral y la confirmación específica de Felipe.
- **Lotes atascados:** si un lote permanece en `EN_PROCESO`, investigar la ejecución y comprobar que no haya trabajos activos antes de modificar su registro.
- **Costos:** revisar el consumo y evitar ejecuciones innecesarias.
- **Seguridad:** no utilizar credenciales administrativas para la API ni compartir contraseñas por canales públicos.
- **API pública:** revisar que los endpoints expongan únicamente información comercial autorizada.
- **Destrucción de datos:** `force_destroy = true` permite eliminar el contenido de `ceibaproject`. Cualquier destrucción requiere coordinación y autorización previa.
- **Recursos externos:** identificar los recursos que no están administrados por Terraform antes del cierre del proyecto.

### Estado general

La infraestructura está desplegada y las verificaciones independientes fueron completadas.

La integración con los datos reales y la prueba integral permanecen pendientes debido a las actividades de corrección y configuración de Neon.

## 7. Destroy

La eliminación definitiva de la infraestructura se realizará después de la sustentación y con autorización del equipo.

Procedimiento:

1. Coordinar con Aura y Felipe qué datos y evidencias deben conservarse.
2. Comprobar que no existan ejecuciones activas.
3. Revisar los recursos que serán eliminados.
4. Generar un plan de destrucción desde `infra`.

```bash
terraform plan -destroy -out=ceiba_destroy.tfplan
terraform show -no-color ceiba_destroy.tfplan
```

5. Aplicar el plan únicamente después de su revisión y autorización.

```bash
terraform apply "ceiba_destroy.tfplan"
```

6. Revisar los recursos externos que no administra Terraform.
7. Coordinar la eliminación de los recursos manuales de Glue, los roles manuales y los servicios externos que corresponda eliminar.
8. Conservar el bucket de estado remoto hasta finalizar las comprobaciones y decidir su disposición definitiva.
9. Revisar Billing posteriormente para comprobar que no existan recursos generando gastos.

No ejecutar la destrucción durante las actividades de desarrollo, integración o limpieza de datos sin un acuerdo previo del equipo.

## Evidencias del despliegue final

[Consultar evidencias de cierre](evidencias-cierre-plataforma.md)
