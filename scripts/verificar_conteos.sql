-- Ejecutar conectado a la base que contiene el esquema retail.
-- Conteos exactos de las 14 tablas y comparación solo para los valores publicados
-- en drive/LEEME.md. No incluye credenciales.
WITH esperados(tabla, filas_esperadas) AS (
    VALUES
        ('factura', 648246::BIGINT),
        ('detalle_factura', 2360406::BIGINT),
        ('pago_factura', 673044::BIGINT),
        ('cliente', 120011::BIGINT)
), conteos(tabla, filas_observadas) AS (
    SELECT 'factura', COUNT(*)::BIGINT FROM retail.factura
    UNION ALL SELECT 'detalle_factura', COUNT(*)::BIGINT FROM retail.detalle_factura
    UNION ALL SELECT 'pago_factura', COUNT(*)::BIGINT FROM retail.pago_factura
    UNION ALL SELECT 'cliente', COUNT(*)::BIGINT FROM retail.cliente
    UNION ALL SELECT 'tienda', COUNT(*)::BIGINT FROM retail.tienda
    UNION ALL SELECT 'horario_tienda', COUNT(*)::BIGINT FROM retail.horario_tienda
    UNION ALL SELECT 'caja', COUNT(*)::BIGINT FROM retail.caja
    UNION ALL SELECT 'producto', COUNT(*)::BIGINT FROM retail.producto
    UNION ALL SELECT 'precio_producto', COUNT(*)::BIGINT FROM retail.precio_producto
    UNION ALL SELECT 'zona_comercial', COUNT(*)::BIGINT FROM retail.zona_comercial
    UNION ALL SELECT 'categoria', COUNT(*)::BIGINT FROM retail.categoria
    UNION ALL SELECT 'marca', COUNT(*)::BIGINT FROM retail.marca
    UNION ALL SELECT 'canal_venta', COUNT(*)::BIGINT FROM retail.canal_venta
    UNION ALL SELECT 'medio_pago', COUNT(*)::BIGINT FROM retail.medio_pago
), tamano AS (
    SELECT pg_size_pretty(pg_database_size(current_database())) AS tamano_base
)
SELECT c.tabla,
       c.filas_observadas,
       e.filas_esperadas,
       CASE
           WHEN e.filas_esperadas IS NULL THEN 'sin valor de referencia'
           WHEN c.filas_observadas = e.filas_esperadas THEN 'coincide'
           ELSE 'difiere'
       END AS comparacion,
       t.tamano_base
FROM conteos AS c
LEFT JOIN esperados AS e USING (tabla)
CROSS JOIN tamano AS t
ORDER BY c.tabla;
