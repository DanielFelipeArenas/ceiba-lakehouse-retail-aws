## Primera entrega · 30 de noviembre de 2026

**Estado del hito: completado.**

Ceiba es un proyecto de análisis de ventas para una cadena de tiendas en Colombia. En esta primera entrega, el equipo preparó la infraestructura en AWS, incorporó los datos de origen, probó reglas para mejorar su calidad y publicó un tablero que permite explorar las ocho vistas de negocio con datos de ejemplo.

### Aportes del equipo

| Integrante | Frente de trabajo | Resultado de la entrega |
| --- | --- | --- |
| Gonzalo Javier Niño Amaris | Infraestructura | Entorno compartido en AWS, infraestructura base con Terraform y organización del repositorio. |
| Aura Lucía Cárdenas | Ingesta de datos | Histórico restaurado en Neon y lotes de julio y agosto procesados en Bronze y verificados con Athena. |
| Daniel Felipe Arenas | Calidad y modelo analítico | Transformaciones Silver probadas en local, reglas de deduplicación y diseño SQL del esquema `dw`. |
| Viviana Marcela Jiménez Rojas | Tablero y API | Tablero publicado en Vercel, contrato OpenAPI y primer endpoint probado e integrado localmente con el resumen de ventas. |

### Infraestructura en AWS · Javier

Javier trabajó en la infraestructura que sostiene el recorrido de los datos. Utilizó Terraform para describir los recursos en código y organizó el repositorio y el flujo de ramas para que cada integrante pudiera desarrollar su componente.

El alcance del hito incluyó seguridad, almacenamiento en S3, catálogo de datos y control del presupuesto. En la región de Ohio (`us-east-2`), el bucket `ceibaproject` reúne los archivos del proyecto. El entorno también cuenta con almacenamiento para los recursos de AWS Glue y para el estado de Terraform.

### Restauración e ingesta · Aura

Aura restauró en PostgreSQL, alojado en Neon, la base histórica de enero de 2025 a junio de 2026. Verificó las **14 tablas** del esquema `retail` y **16 restricciones de llave foránea**. El histórico incluye 648.246 facturas y 2.360.406 líneas de detalle.

Para los lotes mensuales, conservó los archivos originales en **S3 Landing** y desarrolló un proceso en **AWS Glue con PySpark**. Julio llegó en CSV y agosto en JSONL. El proceso unificó los nombres de los campos, separó los productos y pagos que venían dentro de cada venta y escribió cuatro tablas Iceberg en **Bronze**.

**Conteos verificados en Amazon Athena**

| Tabla Bronze | Julio | Agosto | Total |
| --- | ---: | ---: | ---: |
| Clientes | 2.628 | 2.622 | 5.250 |
| Detalles de factura | 151.280 | 150.755 | 302.035 |
| Facturas | 40.419 | 40.210 | 80.629 |
| Pagos de factura | 41.952 | 41.725 | 83.677 |
| **Total de registros** | **236.279** | **235.312** | **471.591** |

Los 471.591 registros corresponden a los dos lotes mensuales. Dentro de ese total, 80.629 son filas de factura antes de la limpieza.

### Calidad de datos y modelo analítico · Felipe

Felipe preparó y probó en local la transformación de **Bronze a Silver** con una muestra de enero de 2026. Trabajó sobre facturas, detalles, pagos y clientes. La primera ejecución de la muestra produjo **35.260 facturas**.

En una prueba con los encabezados de julio y agosto, identificó **317 filas duplicadas exactamente** y **cuatro grupos de facturas** con el mismo identificador y la misma fecha de actualización, pero con importes diferentes. Preparó una regla para separar esos conflictos y revisarlos antes de calcular las ventas.

También diseñó el esquema analítico `dw`, con ocho dimensiones, una tabla de metas y tres tablas de resumen. Documentó qué representa cada fila y cómo relacionar las tablas para que los indicadores puedan consultarse sin contar una factura varias veces.

### Tablero de ventas y API · Viviana

Viviana desarrolló el tablero en **Next.js, React y JavaScript**, lo adaptó a escritorio y móvil y publicó el prototipo en **Vercel**. La gerencia puede explorar ocho vistas:

| Vista | Pregunta que responde |
| --- | --- |
| Ventas y ticket | ¿Cuánto vendimos, cuántas facturas hubo y cuánto compró en promedio cada cliente por transacción? |
| Ranking de tiendas | ¿Qué tiendas lideran las ventas de la selección? |
| Canales y medios de pago | ¿Por dónde compran los clientes y cómo pagan? |
| Cumplimiento de metas | ¿Qué porcentaje de su meta alcanzó cada tienda? |
| Mapa por departamento | ¿Cómo se distribuyen las ventas entre departamentos? |
| Productos | ¿Qué categorías y marcas venden más y cuánto aporta la marca propia? |
| Ventas por día y hora | ¿Cómo se acumulan las ventas según el día de la semana y la hora? |
| Tiendas abiertas | ¿Qué tiendas están abiertas en la fecha y hora consultadas? |

El contrato inicial quedó documentado en [`docs/openapi.yaml`](./docs/openapi.yaml). Para probarlo, se implementó en Node.js el endpoint `GET /v1/kpis/sales-summary`. En el entorno local, el tablero solicita el resumen al cambiar de departamento y permite reintentar si el servicio está apagado.

En **Postman** se probaron tres escenarios: una consulta para Santander, un período sin datos y un rango de fechas inválido. Para Santander en junio de 2026, la API de ejemplo devolvió **$10.000.000 en ventas netas, 200 facturas, $50.000 de ticket promedio y 2,4 unidades por ticket**.

### Alcance de la demostración

La entrega permite mostrar tres resultados por separado: la ingesta de datos reales verificada en AWS, las pruebas locales de calidad y el funcionamiento del tablero con datos de ejemplo. El tablero publicado en Vercel utiliza esos datos de ejemplo. La conexión entre el tablero y el primer endpoint se probó localmente.

### Documentación y evidencias

- [Documentación del tablero](./dashboard/README.md)
- [Contrato de la API en OpenAPI](./docs/openapi.yaml)
- [Bitácora de desarrollo del tablero](./docs/bitacora_desarrollo_ceiba.md)
- [Capturas de las pruebas de la API](./docs/images/api-test/)