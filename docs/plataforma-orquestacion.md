# Plataforma, orquestación y entrega

Responsable: Javier. Suplente: Aura. Lo verifican Felipe (Terraform, apply y destroy), Aura (Step Functions y `etl_control`) y Viviana (presupuesto, alarmas y registro de corridas).

## 1. Qué hace este módulo

Define con Terraform la infraestructura de AWS del proyecto Ceiba (región `us-east-2`), controla el presupuesto y orquesta el pipeline por lotes. Todo se crea y se destruye con Terraform, salvo lo que se indica en la sección 6.

| Módulo | Qué crea |
|---|---|
| Estado remoto | Bucket `ceiba-tfstate-gjn01`, con versionado y acceso público bloqueado. Se creó a mano, fuera de Terraform, para que el `destroy` no lo borre. El bloqueo del estado usa `use_lockfile`. |
| `observability` | Presupuestos `ceiba-10usd` y `ceiba-20usd` con aviso por correo al 80 % y al 100 %. Miden el consumo real, sin descontar créditos. Tema SNS `ceiba-alertas` con su suscripción por correo. |
| Almacenamiento (`infra/main.tf`) | Bucket `ceibaproject`, importado a Terraform sin tocar sus archivos. Tiene `force_destroy = true` y bloqueo de acceso público. Un solo bucket con prefijos `landing/`, `bronze/` y `athena-results/`. |
| `security` | Roles `ceiba-glue`, `ceiba-lambda`, `ceiba-stepfunctions` y `ceiba-api`, con permisos mínimos. Secretos vacíos `ceiba/neon-origen`, `ceiba/neon-dw`, `ceiba/neon-dw-lectura` y `ceiba/hmac-documento`, con `recovery_window_in_days = 0`. |
| `catalog` | Bases de Glue `landing`, `bronze` (importada), `bronze_v2`, `silver` y `gold`. Crawler `ceiba-landing` sin horario: se ejecuta a mano y solo cuando hay archivos nuevos. |
| `orchestration` | Tabla DynamoDB `etl_control` (llave `lote_id`, pago por uso) y máquina de estados `pipeline_retail`. |

### Cómo funciona `pipeline_retail`

1. **RegistrarLote:** escribe el lote en `etl_control` con estado `EN_PROCESO`, solo si no existía o si estaba `FALLIDO`.
2. Si el lote ya estaba registrado (por ejemplo `COMPLETADO`), la condición falla y la máquina termina en **LoteYaProcesado** sin lanzar ningún job. Así un lote ya procesado no vuelve a sumar.
3. **ToBronze:** lanza el job de Glue `ceiba-landing-to-bronze` y espera a que termine, con reintento si hay una ejecución concurrente.
4. **MarcarCompletado** si todo salió bien, o **MarcarFallido** y **PipelineFallo** si algo falló.

Los pasos de Silver, Gold y `load_serving` se agregan cuando el módulo `etl` de Felipe esté integrado.

## 2. Decisiones tomadas

- Un solo bucket con prefijos, siguiendo lo que ya cargó Aura, en lugar de un bucket por capa.
- Lo que se creó a mano y es del proyecto (`ceibaproject`, la base `bronze`) se importó a Terraform en vez de recrearse, para no perder datos.
- Cada servicio tiene su propio rol. La API usa `ceiba-api`, que solo lee `ceiba/neon-dw-lectura` y escribe logs, sin acceso a S3. Fue una observación de la revisión del Pull Request.
- Los secretos se crean vacíos. Los valores se cargan a mano en Secrets Manager y nunca pasan por el repositorio ni por el estado de Terraform.
- Los presupuestos excluyen créditos para que las alarmas salten aunque la cuenta esté en el plan gratuito.

## 3. Cómo se ejecuta

Requisitos: Terraform 1.10 o superior, AWS CLI y una sesión iniciada con `aws login` (región `us-east-2`).

Estado remoto, una sola vez:

```
aws s3api create-bucket --bucket ceiba-tfstate-gjn01 --region us-east-2 --create-bucket-configuration LocationConstraint=us-east-2
aws s3api put-bucket-versioning --bucket ceiba-tfstate-gjn01 --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket ceiba-tfstate-gjn01 --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

Variables locales. Cada persona crea su `infra/terraform.tfvars`, que Git ignora:

```
alert_emails = ["correo@ejemplo.com"]
```

Aplicar, siempre desde la carpeta `infra`:

```
terraform init
terraform fmt -recursive
terraform validate
terraform plan
terraform apply
```

Si una orden dice `session has expired`, se repite `aws login`. El número de cuenta nunca se escribe en archivos del repositorio.

## 4. Cómo se comprueba

- `terraform plan` debe terminar con `No changes.` después de un `apply`.
- `terraform state list` muestra los recursos que Terraform administra, por ejemplo las cinco bases de Glue y el crawler.
- En la consola de AWS se ven los presupuestos, el tema SNS, la tabla, la máquina de estados y los roles.
- **Prueba de idempotencia:**
  1. Se registra `base_inicial` como `COMPLETADO` en `etl_control`.
  2. Se inicia `pipeline_retail` con `batch_id = base_inicial` y `modo = validar`.
  3. Resultado esperado: la ejecución termina en `LoteYaProcesado` sin lanzar ningún job de Glue.

## 5. Evidencia

| Entrega | Resultado |
|---|---|
| Observabilidad | `Apply complete! 4 added`: dos presupuestos, tema SNS y suscripción. |
| Seguridad | `Apply complete! 10 added`: tres roles, sus políticas y dos secretos. |
| Almacenamiento y catálogo | Bucket y bloqueo importados. Catálogo: `1 imported, 4 added, 1 changed`. |
| Orquestación | `etl_control` y `pipeline_retail` creadas (1 recurso cada vez). |
| Secreto HMAC y `bronze_v2` | `2 added, 1 changed`. |
| Rol de la API | `4 added`: rol, política, vinculación y secreto de lectura. |
| Prueba de idempotencia | Ejecución exitosa en 0,144 s y 4 transiciones, terminada en `LoteYaProcesado`, sin job de Glue. |

Capturas a incluir en `docs/images/` (tapar el número de cuenta antes de subirlas):

- `pipeline-grafo.png`: grafo de la ejecución de prueba.
- `pipeline-ejecucion.png`: detalle de la ejecución.
- Presupuestos y tema SNS en la consola.

## 6. Pendientes y riesgos

- **Silver, Gold y `load_serving`:** faltan en la máquina hasta que llegue el módulo `etl` de Felipe por Pull Request.
- **OIDC para GitHub Actions:** falta el Pull Request de Aura con el proveedor y su rol, y revisar que solo acepte este repositorio, la rama `main` y los artefactos de Glue.
- **Endpoint de API Gateway:** pendiente, incluidos CORS y throttling.
- **No se borran con el `destroy`:** el bucket del estado, los roles de Glue creados a mano (`AWSGluePowerUserRole` y `AWSGluePowerUser-1`), los jobs de Glue de ingesta mientras no estén en Terraform, y lo que viva en Neon y en el hosting del tablero. Se eliminan a mano al final.
- **`force_destroy = true` en `ceibaproject`:** el `destroy` borra todos los datos. El ensayo del 5 de diciembre debe acordarse con Aura y Felipe para no perder la carga.
- **Costos:** los presupuestos avisan pero no frenan nada. Se revisa Billing a diario y cada corrida se anota en el registro compartido.
- **Lote atascado:** si una ejecución se corta a mano, el lote queda `EN_PROCESO`. Se corrige borrando su registro en `etl_control`.
- **Correo de SNS:** confirmar la suscripción, o las alertas por SNS no llegan.

## 7. Destroy

1. Revisar con Aura y Felipe qué datos de `ceibaproject` hay que conservar.
2. Desde `infra`: `terraform destroy`.
3. Eliminar a mano lo listado en la sección 6.
4. Revisar Billing al día siguiente para confirmar que nada sigue facturando.