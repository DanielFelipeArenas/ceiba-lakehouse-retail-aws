# Bitácora técnica — Integración de la API de Ceiba

**Responsable:** Viviana Jiménez Rojas  
**Proyecto:** Ceiba Lakehouse Retail AWS  
**Fecha:** 6 de diciembre de 2026 (jornada nocturna, hora Colombia)  
**Repositorio:** [ceiba-lakehouse-retail-aws](https://github.com/DanielFelipeArenas/ceiba-lakehouse-retail-aws)  
**Rama:** `fix/api-integration`  
**Estado:** correcciones subidas; despliegue y pruebas de integración pendientes.

## 1. Objetivo

Preparar la API de indicadores para consumir datos reales del Data Warehouse de Neon, corregir errores de ejecución, garantizar la lectura de nuevas publicaciones sin actualizar manualmente las fechas de cobertura y preparar la configuración de Lambda para la integración con el dashboard de Next.js. Mantener intacto el procesamiento del lote 3, reservado para la sustentación.

## 2. Entorno de trabajo

Se utilizó Git Worktree para separar las correcciones de API de los avances locales del frontend y evitar mezclar cambios de otros integrantes.

| Carpeta | Rama | Propósito |
|---|---|---|
| `ceiba-lakehouse-retail-aws` | `Viviana_branch` | Desarrollo original del dashboard |
| `ceiba-api-fixes` | `fix/api-integration` | Correcciones de API y configuración de Terraform |

Ambas carpetas pertenecen al mismo repositorio. La rama de correcciones se creó a partir de `origin/main`. Se utilizó Python 3.12 y un entorno virtual con Psycopg, Boto3 y Pytest.

## 3. Verificación previa de los datos en Neon

Se comprobó la disponibilidad del DW y se preparó el acceso de solo lectura mediante el rol `api_ro` y el secreto `ceiba/neon-dw-lectura` en AWS Secrets Manager. No se registran credenciales en esta bitácora.

| Elemento | Resultado de las comprobaciones |
|---|---|
| Cobertura de ventas | 2025-01-01 a 2026-08-31; 608 días |
| Tiendas | 150 |
| Facturas | 720.208 |
| Ventas netas | COP 109.992.260.304,71 |
| Unidades | 3.532.451,375 |
| Ticket promedio | COP 152.722,91 aprox. |
| Unidades por ticket | 4,90 aprox. |
| Pagos | 747.710 |
| Metas | 2.921 registros, distribuidos en 20 meses |
| Horarios | 1.050 registros; sin diferencias entre los horarios vigentes consultados para agosto y diciembre |
| Publicación | `dw.control_publicacion.fecha_corte = 2026-08-31` |

Se revisó la consistencia de importes entre agregados y los permisos de lectura. Estas comprobaciones corresponden a la publicación existente, no a datos futuros del lote 3 ni a una prueba integral de todos los jobs en AWS.

Observaciones: seis tiendas carecían de coordenadas; ocho presentaban área inválida o faltante. La interpretación ISO de los horarios, los días sin servicio y los estados administrativos se sustentó en evidencia de los datos, pero no en una definición explícita del profesor. No se confirmó si las metas incluyen IVA.

## 4. Correcciones realizadas en la API

### 4.1. Parámetros de consultas SQL

Se corrigieron 92 marcadores de parámetros Psycopg con espacios indebidos entre el cierre del nombre y la letra `s`. Ejemplo:

```sql
-- Antes
%(start_date) s
-- Después
%(start_date)s
```

Archivos modificados en `api/queries/`:

- `mix_channels.sql`
- `mix_payments.sql`
- `open_status.sql`
- `product_brands.sql`
- `product_categories.sql`
- `products_share.sql`
- `sales_by_time.sql`
- `sales_map.sql`
- `sales_targets.sql`

### 4.2. Cobertura dinámica y consistencia de lecturas

- `api/handler.py`: validación de cobertura mediante `dw.control_publicacion` y fechas mínima y máxima de `dw.agg_tickets_hora_canal`, limitada por el corte publicado. Se mantienen las verificaciones de disponibilidad de datos.
- `api/database.py`: transacciones de solo lectura con aislamiento `REPEATABLE_READ`.
- `api/remaining.py`: validaciones y consultas dentro de una misma transacción; tiempo máximo local de consulta y validación de filtros.

Esto permite reconocer una publicación posterior sin depender de fechas fijas en las variables antiguas de cobertura. La validación por extremos no demuestra por sí sola continuidad de todos los días de publicaciones futuras.

### 4.3. Tiendas abiertas

Se ajustó la evaluación de horarios con zona `America/Bogota`, horarios nocturnos, tiendas 24 horas, días sin servicio y estados administrativos. Se adoptaron `A` como activo, `C` como cerrado y `R` como desconocido. No se aplica un horario especial por festivos porque no existe una fuente que lo defina.

La respuesta incluye `scheduleSnapshotDate` e `isEstimated`, pues representa una estimación según los horarios publicados y no una observación en tiempo real.

### 4.4. Documentación y pruebas

- `api/README.md`: actualización de instrucciones y comportamiento de la API.
- `docs/openapi.yaml`: actualización del contrato a versión 1.0.3.
- `api/tests/test_routes.py`: ampliación de pruebas automatizadas, incluyendo cobertura y horarios.

## 5. Resultados y evidencias locales

```cmd
python api\build_lambda.py
dir api\build
python -m pytest api/tests/test_routes.py -q
git diff --check
git diff --stat
```

Resultados registrados:

- Paquete `api/build/api_kpis.zip`: 22.689.768 bytes, generado el 6 de diciembre a las 11:22 p. m.
- Pytest: **32 passed in 2.79s**.
- Primer conjunto de cambios: 15 archivos, 892 inserciones y 241 eliminaciones.
- `git diff --check`: sin errores; únicamente advertencias de conversión LF/CRLF en los documentos antes del commit.

Las pruebas unitarias utilizan datos simulados/mocks; no sustituyen la ejecución de los nueve endpoints contra la Lambda desplegada y Neon.

## 6. Configuración de Terraform

Con autorización de Javier, se modificó exclusivamente `infra/api.tf`, en el valor predeterminado de `api_data_settings`:

```hcl
variable "api_data_settings" {
  description = "Non-secret dataset verification flags and coverage."
  type        = map(string)

  default = {
    SALES_DATA_VERIFIED         = "true"
    SALES_COVERAGE_START        = "2025-01-01"
    SALES_COVERAGE_END          = "2026-08-31"
    TARGET_DATA_VERIFIED        = "true"
    PAYMENT_DATA_VERIFIED       = "true"
    BRAND_DATA_VERIFIED         = "true"
    CATALOG_DATA_VERIFIED       = "true"
    SCHEDULE_DATA_VERIFIED      = "true"
    SCHEDULE_SNAPSHOT_DATE      = "2026-08-31"
    STORE_ACTIVE_STATUS         = "A"
    STORE_CLOSED_STATUS         = "C"
    SCHEDULE_WEEKDAY_CONVENTION = "iso"
  }
}
```

Las fechas se conservaron conforme a la instrucción de Javier. La nueva lógica de API consulta la publicación directamente en Neon. Las banderas se habilitaron con base en las comprobaciones realizadas y las salvedades documentadas anteriormente.

No se modificaron `infra/modules/api/main.tf` ni `infra/modules/api/variables.tf`: el módulo ya valida las claves y combina la configuración con las variables predeterminadas y el ARN del secreto.

**Precaución:** los valores de un archivo `.tfvars`, variables de entorno de Terraform o argumentos de línea de comandos pueden sobrescribir los defaults. Javier debe revisar la configuración efectiva y el plan antes de aplicar.

No se ejecutó `terraform apply`, no se cambió el estado de Terraform ni se modificó directamente la configuración de Lambda desde AWS en esta etapa. El despliegue queda a cargo de Javier.

## 7. Registro de commits y Pull Requests

| Commit | Mensaje | Alcance |
|---|---|---|
| `d548207` | `fix(api): resolve SQL parameters and enable dynamic data coverage` | 15 archivos de API, consultas, pruebas y documentación |
| `8aa4554` | `chore(infra): configure verified API dataset settings` | Solo `infra/api.tf`: 15 inserciones, 3 eliminaciones |

Ambos commits se subieron exitosamente a `origin/fix/api-integration`. El primer PR fue aprobado por el compañero; la captura posterior muestra la rama un commit por delante y tres por detrás de `main`, lo que es consistente con que el primer cambio ya se integró. Se optó por reutilizar la misma rama para un segundo PR de variables. La conversación indica que se completó ese paso, pero no se dispone aquí de su número ni confirmación de merge.

En paralelo se revisó el PR #21 de Javier, que incorpora `src.zip` en los jobs Gold y Load Serving para solucionar el error de importación de `src`. Es un cambio ajeno a los commits de esta bitácora.

## 8. Alcance de la intervención y lote 3

Los cambios de esta rama corresponden a la capa de consulta, documentación, pruebas y configuración de Lambda. No se modificaron jobs ETL, Glue, Step Functions, S3 ni la lógica de carga de Neon en estos commits. No se ejecutó el lote 3 como parte de estas correcciones.

Comportamiento esperado durante la sustentación: el pipeline publica septiembre en Neon, actualiza `control_publicacion`, la API reconoce la nueva cobertura y el dashboard ofrece septiembre sin editar fechas manualmente. Este último flujo aún debe completarse y probarse; no se considera demostrado.

## 9. Pendientes para la siguiente jornada

### API e infraestructura

- [ ] Confirmar el merge del PR de variables.
- [ ] Comprobar la posible discrepancia entre `product_share` en el código y `products_share.sql` en las consultas; corregir si se confirma.
- [ ] Exponer la cobertura publicada en `/v1/kpis/filter-options` (propuesta aditiva, sin ruta nueva); actualizar contrato y pruebas correspondientes.
- [ ] Coordinar con Javier la generación del ZIP desde el código final integrado y la revisión del plan de Terraform, sin cambios inesperados en ETL ni lote 3.
- [ ] Javier ejecuta el `apply` y se confirma la configuración efectiva de Lambda.
- [ ] Ejecutar pruebas reales de los nueve endpoints, contrastando resultados con Neon.

### Dashboard

- [ ] Volver a la carpeta original y revisar los cambios locales antes de actualizar la rama; no ejecutar `git pull` indiscriminadamente.
- [ ] Conservar el diseño existente y revisar `page.js`, `dashboardApi.js` y `DashboardRequest.js`.
- [ ] Habilitar filtros de departamento, tienda y periodos según el contrato.
- [ ] Implementar selector dinámico de meses basado en cobertura publicada.
- [ ] Validar las ocho vistas: ventas y ticket, ranking, canales y pagos, metas, mapa, productos, día y hora, tiendas abiertas.
- [ ] Mostrar estados de carga, error, datos vacíos y fecha de referencia de horarios.
- [ ] Ejecutar la compilación de Next.js y pruebas de integración.
- [ ] Desplegar la versión final en Vercel tras las verificaciones.

## 10. Referencia de endpoints

Base de API utilizada en el proyecto: `https://6wmrppuc23.execute-api.us-east-2.amazonaws.com`.

| Método | Ruta |
|---|---|
| GET | `/v1/kpis/sales-summary` |
| GET | `/v1/kpis/store-ranking` |
| GET | `/v1/kpis/sales-mix` |
| GET | `/v1/kpis/sales-targets` |
| GET | `/v1/kpis/sales-map` |
| GET | `/v1/kpis/products` |
| GET | `/v1/kpis/sales-by-time` |
| GET | `/v1/stores/open-status` |
| GET | `/v1/kpis/filter-options` |

## 11. Conclusión

La jornada permitió corregir la API, generar su paquete de despliegue, aprobar 32 pruebas unitarias y versionar la configuración de Terraform sin ejecutar cambios de infraestructura. El siguiente objetivo es completar la integración del dashboard y verificar la API desplegada con datos reales, dejando intacto el lote 3 hasta la sustentación.

---
*Bitácora reconstruida a partir de los comandos, resultados y decisiones registrados en la conversación. No constituye una auditoría independiente del repositorio remoto ni de AWS. Los puntos no confirmados se mantienen como pendientes.*
