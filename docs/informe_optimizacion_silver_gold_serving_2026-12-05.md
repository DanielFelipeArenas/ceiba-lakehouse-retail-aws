# Informe de cierre · Optimización de Silver, Gold y Serving

**5 de diciembre de 2026.** Silver alcanzó la meta local de cinco minutos en la tercera prueba. Procesó la misma entrada en **4 min 50 s**, frente a **8 min 15 s** en la primera corrida local comparable. La carga en PostgreSQL también se aceleró. Los 15 modelos finales conservaron sus conteos, con cero duplicados por clave y cero faltantes obligatorios.

## Evolución en tres pruebas

Se usó el histórico con los lotes 1 y 2, corte al 31 de agosto de 2026 y Glue 5 local con dos hilos, 4 GB de memoria del driver y dos particiones de shuffle. Las pruebas 2 y 3 reutilizaron Bronze. La referencia histórica de diez minutos corresponde a AWS y se excluye del cálculo de mejora local.

| Medida | Prueba 1 | Prueba 2 | Prueba 3 |
|---|---:|---:|---:|
| Silver | 494,7 s | 334,6 s | **290,13 s** |
| Gold | 126,7 s | 120,6 s | 122,40 s |
| Carga de Serving | 175,1 s | ≈179 s | **136,87 s** |
| Silver + Gold + carga | 796,5 s | ≈634,2 s | **549,40 s** |
| Parquet Silver | 460,01 MB | 172,21 MB | 172,32 MB |
| PostgreSQL tras compactar | 623,65 MB¹ | 608,80 MB | **608,39 MB** |

¹ Primera compactación verificada. En una recarga posterior se observaron tamaños mayores durante el mantenimiento y un bloqueo entre sesiones. Las pruebas siguientes usaron bases nuevas. El valor de Silver de la primera prueba corresponde al recuento de bytes recuperado en el informe 2. Los tamaños de esta tabla usan MB decimales.

Entre la primera y la tercera prueba, **Silver redujo su tiempo un 41,4 %** y sus archivos ocuparon **un 62,5 % menos**. Gold varió apenas 1,8 s entre las dos últimas corridas. El total de la prueba 3 equivale a **9 min 9 s** desde Silver hasta terminar la carga. La compactación posterior tardó otros **35,59 s**. Cada versión se midió una vez, por lo que estos tiempos describen las corridas observadas.

## Qué cambió y por qué

| Etapa | Cambios y decisiones |
|---|---|
| **Silver · reglas y trazabilidad** | Se conservaron los campos de control de Bronze durante la deduplicación. En las cuatro salidas grandes se conserva `_lote` y se retiran el hash de registro, origen, fuente y fecha de ingesta después de su uso. Las copias de texto usadas para auditar conversiones también se descartan. La versión ganadora sigue pasando por validación de negocio. |
| **Silver · rendimiento** | Se evitó escribir cuarentenas vacías y se incorporó la limpieza de salidas de cuarentena obsoletas al repetir una corrida. La búsqueda de colisiones agrupa por identificador de factura. Detalles y pagos se cruzan con un calendario reducido, se escriben por separado y liberan su caché al terminar. Spark puede decidir si difunde el calendario según su tamaño. En el Bronze local, los nombres de fuente se resuelven antes de filtrar. |
| **Gold · modelo y control** | Se conservaron el detalle de ventas y pagos, los seis agregados y el nivel de detalle que requieren los KPI. Se verificaron el contrato de salida y la conciliación mensual. Los hechos detallados permanecen en Gold y Serving recibe dimensiones, metas y agregados. |
| **Serving · carga y espacio** | Se ordenan las filas por clave en tablas temporales antes de insertarlas y se preparan lotes con PyArrow para la operación COPY de PostgreSQL. La carga y el mantenimiento comparten un bloqueo de base de datos. La compactación comprueba la equivalencia de dos resúmenes antes de convertirlos en vistas. Se conservaron las claves y el ajuste de ocupación de los índices de los dos agregados más grandes. |

El ahorro principal de espacio ocurrió en Silver entre las pruebas 1 y 2. En Serving, la última ronda ahorró **0,40 MB** respecto a la prueba 2 y redujo el tiempo de carga unos **42 s**. El agregado de marcas por día ocupa por sí solo **295,31 MB** con índices. Cambiar su granularidad modificaría las consultas que puede responder el tablero, por lo que se mantuvo el modelo.

## Calidad y tamaño de la base final

- **Conciliación.** En las 11 entidades conciliadas, cada fila Bronze quedó explicada como salida Silver, duplicado, versión descartada o cuarentena. Se eliminaron **1.874 duplicados exactos** y **7.594 versiones anteriores**. La cuarentena recibió cero filas. Los conteos de las 12 salidas Silver y las 17 salidas Gold coincidieron con la prueba 2.
- **Serving.** Las 13 tablas y las dos vistas coincidieron en filas con Gold. Al agrupar por clave primaria o por el nivel de detalle de cada vista se obtuvieron **cero filas duplicadas sobrantes**. Las 17 claves foráneas estaban validadas.
- **Campos vacíos.** Se encontraron **cero faltantes obligatorios**, **cero textos en blanco** y **99.607 celdas NULL opcionales**. Entre ellas había 41.766 rangos de edad y 27.957 valores de género ausentes en la dimensión cliente. Se conservó el significado de los campos opcionales. En el detalle de venta, la regla de negocio normalizó a cero los descuentos vacíos.
- **Destino verificable.** La prueba 3 cargó `ceiba_star_local_20261205_v3`, esquema `dw`, en PostgreSQL local de Docker, puerto `5434`. Tras compactar se midieron **608.394.263 bytes**. La copia local de referencia `retail_local` figuraba con **654.318.615 bytes** en el informe 2. La diferencia es **45,92 MB (7,02 %)**. Con la escala binaria redondeada que muestra `pg_size_pretty`, la comparación se lee **580 MB frente a 624 MB**.

## Decisiones de integración y alcance en AWS

**Orquestación por lote.** Step Functions controla la secuencia Bronze → Silver → Gold → Load Serving. Se acordó conservar el marcador de publicación como comprobación adicional de que los archivos pertenecen a la ejecución esperada. El marcador detecta ciertos cruces y reintentos; por sí solo no bloquea S3 ni pone lotes en cola. Para el flujo académico a demanda, la pauta propuesta es iniciar el siguiente lote cuando el anterior termine Load Serving. La serialización global queda para revisión con el responsable de la infraestructura.

**Nombres y entrega.** El módulo de reglas pasó de `reglas.py` a `rules.py` y el módulo compartido de publicación a `publication.py`. Se verificaron las importaciones de Silver, Gold y Load Serving en la imagen de Glue 5. Los commits quedan a cargo del autor, con mensajes en inglés bajo la convención Conventional Commits.

**Alcance de las pruebas.** Pasaron las **28 pruebas automáticas** y se completó el flujo local desde Bronze existente hasta una base nueva. La prueba 3 utilizó una clave HMAC temporal, que puede afectar ligeramente la compresión. En AWS, la configuración prevé `ceiba/hmac-documento` para Silver, lectura de S3 para Gold y `ceiba/neon-dw` con TLS para Load Serving. La ejecución administrada requiere los scripts y `src.zip` actualizados, los valores de los secretos y la migración `004_publicacion.sql` en el DW. La verificación en AWS y el lote 3 de la sustentación siguen pendientes.

## Evidencia

[Prueba 1 · Línea base local y primera compactación](informe_1_2026-12-05.md) · [Prueba 2 · Reducción de Silver y carga ordenada](informe_2_2026-12-05.md) · [Prueba 3 · Tiempos, conciliación y calidad por columna](informe_3_2026-12-05.md)
