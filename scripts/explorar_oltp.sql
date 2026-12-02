-- Consultas de inspección, sin cambios de datos. Ejecutar en retail_local.
BEGIN READ ONLY;

\echo 'Estados y cantidades de factura'
SELECT estado, COUNT(*) AS filas
FROM retail.factura
GROUP BY estado
ORDER BY estado;

\echo 'Rango de fechas local Colombia por prefijo'
SELECT prefijo,
       COUNT(*) AS filas,
       MIN(fecha_hora AT TIME ZONE 'America/Bogota') AS primera_fecha_colombia,
       MAX(fecha_hora AT TIME ZONE 'America/Bogota') AS ultima_fecha_colombia
FROM retail.factura
GROUP BY prefijo
ORDER BY primera_fecha_colombia;

\echo 'Distribución mensual por prefijo en hora Colombia'
SELECT date_trunc('month', fecha_hora AT TIME ZONE 'America/Bogota')::date AS mes,
       prefijo,
       COUNT(*) AS facturas
FROM retail.factura
GROUP BY 1, 2
ORDER BY 1, 2;

\echo 'Nulos de cliente en factura'
SELECT COUNT(*) FILTER (WHERE cliente_num_doc IS NULL) AS cliente_documento_nulo,
       COUNT(*) AS total_facturas
FROM retail.factura;

\echo 'Facturas sin detalle y sin pago'
SELECT
  (SELECT COUNT(*)
   FROM retail.factura f
   WHERE NOT EXISTS (
     SELECT 1 FROM retail.detalle_factura d
     WHERE (d.cod_tienda, d.prefijo, d.numero) = (f.cod_tienda, f.prefijo, f.numero)
   )) AS facturas_sin_detalle,
  (SELECT COUNT(*)
   FROM retail.factura f
   WHERE NOT EXISTS (
     SELECT 1 FROM retail.pago_factura p
     WHERE (p.cod_tienda, p.prefijo, p.numero) = (f.cod_tienda, f.prefijo, f.numero)
   )) AS facturas_sin_pago;

\echo 'Conciliación de importes para 20 facturas determinísticas'
WITH muestra AS (
  SELECT cod_tienda, prefijo, numero, total
  FROM retail.factura
  ORDER BY md5(cod_tienda || '|' || prefijo || '|' || numero::text)
  LIMIT 20
), lineas AS (
  SELECT d.cod_tienda, d.prefijo, d.numero, SUM(d.total_linea) AS total_lineas
  FROM retail.detalle_factura d
  JOIN muestra m USING (cod_tienda, prefijo, numero)
  GROUP BY d.cod_tienda, d.prefijo, d.numero
), pagos AS (
  SELECT p.cod_tienda, p.prefijo, p.numero, SUM(p.valor) AS total_pagos
  FROM retail.pago_factura p
  JOIN muestra m USING (cod_tienda, prefijo, numero)
  GROUP BY p.cod_tienda, p.prefijo, p.numero
)
SELECT m.cod_tienda, m.prefijo, m.numero,
       m.total AS total_factura,
       l.total_lineas,
       p.total_pagos,
       l.total_lineas - m.total AS diferencia_lineas_factura,
       p.total_pagos - m.total AS diferencia_pagos_factura
FROM muestra m
LEFT JOIN lineas l USING (cod_tienda, prefijo, numero)
LEFT JOIN pagos p USING (cod_tienda, prefijo, numero)
ORDER BY m.cod_tienda, m.prefijo, m.numero;

\echo 'Tiendas sin coordenadas y longitud del código DANE'
SELECT COUNT(*) FILTER (WHERE latitud IS NULL) AS latitud_nula,
       COUNT(*) FILTER (WHERE longitud IS NULL) AS longitud_nula,
       COUNT(*) FILTER (WHERE length(trim(cod_municipio_dane)) <> 5) AS dane_no_5_caracteres,
       COUNT(*) AS tiendas
FROM retail.tienda;

\echo 'Productos sin EAN13'
SELECT COUNT(*) FILTER (WHERE ean13 IS NULL) AS ean13_nulo,
       COUNT(*) AS productos
FROM retail.producto;

\echo 'Vigencias de horarios'
SELECT COUNT(*) FILTER (WHERE vigente_hasta IS NULL) AS vigentes,
       COUNT(*) FILTER (WHERE vigente_hasta IS NOT NULL) AS historicos,
       COUNT(*) AS horarios
FROM retail.horario_tienda;

\echo 'Tipos de documento y documentos normalizados repetidos'
SELECT tipo_documento, COUNT(*) AS clientes
FROM retail.cliente
GROUP BY tipo_documento
ORDER BY tipo_documento;
SELECT COUNT(*) AS grupos_documento_repetido
FROM (
  SELECT upper(trim(tipo_documento)) AS tipo_documento,
         regexp_replace(upper(trim(numero_documento)), '[ .]', '', 'g') AS numero_documento
  FROM retail.cliente
  GROUP BY 1, 2
  HAVING COUNT(*) > 1
) duplicados;

\echo 'Zona horaria de una fila de ejemplo'
SELECT fecha_hora,
       fecha_hora AT TIME ZONE 'America/Bogota' AS hora_colombia,
       current_setting('TimeZone') AS zona_de_la_sesion
FROM retail.factura
ORDER BY fecha_hora
LIMIT 1;

\echo 'Tamaño de la base local'
SELECT pg_size_pretty(pg_database_size(current_database())) AS tamano_base;

COMMIT;
