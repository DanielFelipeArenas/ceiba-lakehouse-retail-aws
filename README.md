# ceiba-lakehouse-retail-aws
Ceiba es un sistema completo en AWS que convierte la base transaccional de una cadena de tiendas colombiana (≈ 9 millones de filas) en un tablero público de KPIs, y que el equipo destruye con Terraform.

## Empaquetar código Python para AWS Glue

El job `jobs/to_silver.py` importa módulos desde `src/`. AWS Glue recibe el script del job por separado, así que empaqueta `src/` y se añade el ZIP a la ruta de bibliotecas Python:

```powershell
python scripts/empaquetar_src.py
```

El archivo queda en `build/src.zip` (ignorado por Git). En la configuración del job Glue, después de subir el ZIP a S3, agrega su ruta S3 como valor de `--extra-py-files`. No se sube ni se ejecuta nada en AWS desde este repositorio. Spark admite `.zip` mediante `--py-files` y Glue admite rutas S3 mediante `--extra-py-files` ([Spark](https://spark.apache.org/docs/3.5.7/submitting-applications.html), [AWS Glue](https://docs.aws.amazon.com/glue/latest/dg/aws-glue-programming-etl-glue-arguments.html)).

El job requiere una clave HMAC secreta y estable para enlazar clientes; localmente se configura con `CLIENTE_HASH_HMAC_KEY`, y en AWS se recomienda recuperar el secreto de Secrets Manager con `--hash-secret-id`. No la pases como argumento literal ni la guardes en el repositorio.

También requiere `--estados-anulados` en cada ejecución porque el significado de los códigos de estado sigue pendiente de confirmación con Aura. Los timestamps de Bronze sin offset requieren `--timezone-bronze`; déjalo sin definir hasta acordar la zona de origen.
