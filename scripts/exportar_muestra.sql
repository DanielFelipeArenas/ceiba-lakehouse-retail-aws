-- Exporta la muestra de enero de 2026, mes del cambio de prefijo FV01 -> FV02.
-- Ejecutar como `psql -d retail_local -f scripts/exportar_muestra.sql` desde el
-- contenedor PostgreSQL; /workspace/data/muestra debe existir y estar montado.
-- Solo escribe archivos locales ignorados por Git. No contiene credenciales.
SET TIME ZONE 'UTC';

\copy (SELECT f.* FROM retail.factura f WHERE (f.fecha_hora AT TIME ZONE 'America/Bogota') >= TIMESTAMP '2026-01-01 00:00:00' AND (f.fecha_hora AT TIME ZONE 'America/Bogota') < TIMESTAMP '2026-02-01 00:00:00' ORDER BY f.cod_tienda, f.prefijo, f.numero) TO '/workspace/data/muestra/facturas.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

\copy (SELECT d.* FROM retail.detalle_factura d JOIN retail.factura f USING (cod_tienda, prefijo, numero) WHERE (f.fecha_hora AT TIME ZONE 'America/Bogota') >= TIMESTAMP '2026-01-01 00:00:00' AND (f.fecha_hora AT TIME ZONE 'America/Bogota') < TIMESTAMP '2026-02-01 00:00:00' ORDER BY d.cod_tienda, d.prefijo, d.numero, d.linea) TO '/workspace/data/muestra/detalle_factura.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

\copy (SELECT p.* FROM retail.pago_factura p JOIN retail.factura f USING (cod_tienda, prefijo, numero) WHERE (f.fecha_hora AT TIME ZONE 'America/Bogota') >= TIMESTAMP '2026-01-01 00:00:00' AND (f.fecha_hora AT TIME ZONE 'America/Bogota') < TIMESTAMP '2026-02-01 00:00:00' ORDER BY p.cod_tienda, p.prefijo, p.numero, p.secuencia) TO '/workspace/data/muestra/pagos_factura.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

\copy (SELECT c.* FROM retail.cliente c WHERE EXISTS (SELECT 1 FROM retail.factura f WHERE f.cliente_tipo_doc = c.tipo_documento AND f.cliente_num_doc = c.numero_documento AND (f.fecha_hora AT TIME ZONE 'America/Bogota') >= TIMESTAMP '2026-01-01 00:00:00' AND (f.fecha_hora AT TIME ZONE 'America/Bogota') < TIMESTAMP '2026-02-01 00:00:00') ORDER BY c.tipo_documento, c.numero_documento) TO '/workspace/data/muestra/clientes.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

\copy (SELECT * FROM retail.tienda ORDER BY cod_tienda) TO '/workspace/data/muestra/tienda.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.horario_tienda ORDER BY cod_tienda, dia_semana, vigente_desde) TO '/workspace/data/muestra/horario_tienda.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.caja ORDER BY cod_tienda, num_caja) TO '/workspace/data/muestra/caja.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.zona_comercial ORDER BY cod_zona) TO '/workspace/data/muestra/zona_comercial.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.producto ORDER BY sku) TO '/workspace/data/muestra/producto.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.precio_producto ORDER BY sku, cod_zona, vigente_desde) TO '/workspace/data/muestra/precio_producto.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.categoria ORDER BY cod_categoria) TO '/workspace/data/muestra/categoria.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.marca ORDER BY cod_marca) TO '/workspace/data/muestra/marca.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.canal_venta ORDER BY cod_canal) TO '/workspace/data/muestra/canal_venta.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy (SELECT * FROM retail.medio_pago ORDER BY cod_medio_pago) TO '/workspace/data/muestra/medio_pago.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
