# Evidencias de cierre de plataforma y orquestación

Fecha: 6 de diciembre de 2026. Responsable: Javier. Región: `us-east-2`.

## Despliegue final

Registro original de Terraform (extracto sin identificadores de cuenta):

```text
aws_iam_role.xlsx_to_csv: Creation complete after 1s [id=ceiba-xlsx-to-csv]
module.etl.aws_glue_job.etl["to_gold"]: Modifications complete after 1s [id=ceiba-to-gold]
module.etl.aws_glue_job.etl["load_serving"]: Modifications complete after 1s [id=ceiba-load-serving]
module.etl.aws_glue_job.etl["to_silver"]: Modifications complete after 1s [id=ceiba-to-silver]
aws_cloudwatch_log_group.xlsx_to_csv: Creation complete after 1s [id=/aws/lambda/ceiba-xlsx-to-csv]
module.catalog.aws_glue_crawler.analytics["silver"]: Modifications complete after 1s [id=ceiba-silver]
module.catalog.aws_glue_crawler.analytics["gold"]: Modifications complete after 1s [id=ceiba-gold]
aws_iam_role_policy.xlsx_to_csv: Creation complete after 1s [id=ceiba-xlsx-to-csv:ceiba-xlsx-to-csv-acceso]
aws_lambda_function.xlsx_to_csv: Creation complete after 20s [id=ceiba-xlsx-to-csv]
Apply complete! Resources: 2 imported, 4 added, 6 changed, 0 destroyed.
```

[Registro de terminal](evidencias/terraform-apply.txt).

Se actualizaron los jobs Silver, Gold y Serving, los crawlers Silver y Gold y la máquina `pipeline_retail`. Se creó la Lambda `ceiba-xlsx-to-csv` con su rol, política y grupo de logs. El despliegue no destruyó recursos. Las rutas permanentes de publicación son `silver/` y `gold/`; los lotes deben ejecutarse secuencialmente.

## Integración de API y control de cambios

PR #10: integración de API y dashboard, fusionado.

![PR 10 fusionado](evidencias/pr10-api.png)

PR #11: configuración CORS, fusionado.

![PR 11 fusionado](evidencias/pr11-cors.png)

Validación CI de la actualización documental: comprobación exitosa y despliegue omitido en el PR.

![Validación documental](evidencias/pr-documentacion-ci.png)

Validación CI del último cambio: comprobación exitosa, sin conflictos. La captura corresponde al estado anterior a la fusión; no demuestra por sí sola el merge.

![Validación CI](evidencias/pr-ci-final.png)

## Pruebas y cierre pendiente

La prueba de Lambda en modo `dry_run` y la respuesta HTTP 200 de la API con filtros vacíos se reportaron durante la sesión de trabajo. No se adjunta una captura de esas pruebas porque no está disponible entre las imágenes recuperadas. No se acredita escritura efectiva de CSV ni disponibilidad de datos de negocio.

Pendiente: ejecutar los lotes 1 y 2 secuencialmente, catalogar Silver y Gold y comprobar el dashboard con datos. El lote 3 se reserva exclusivamente para la sustentación en vivo. No se ejecutará antes.
