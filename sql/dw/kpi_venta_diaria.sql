-- Parámetros: $1 = fecha de negocio, $2 = código de tienda.
SELECT COALESCE(SUM(v.valor_neto), 0) AS venta_neta_cop
FROM dw.agg_ventas_dia AS v
JOIN dw.dim_fecha AS f USING (fecha_sk)
JOIN dw.dim_tienda AS t USING (tienda_sk)
WHERE f.fecha = $1::date AND t.cod_tienda = $2;
