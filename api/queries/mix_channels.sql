SELECT
    c.cod_canal AS "channelId",
    c.nombre AS "channelName",
    CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END AS "departmentId",
    CASE
        WHEN CASE
            WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
        END IS NOT NULL THEN MIN(NULLIF(TRIM(t.departamento), ''))
    END AS "departmentName",
    SUM(v.valor_neto) AS "netSales"
FROM
    dw.agg_ventas_dia v
    JOIN dw.dim_fecha f USING(fecha_sk)
    JOIN dw.dim_tienda t USING(tienda_sk)
    JOIN dw.dim_canal c USING(canal_sk)
WHERE
    f.fecha BETWEEN %(startDate) s
    AND %(endDate) s
    AND (
        CAST(%(departmentId) s AS TEXT) IS NULL
        OR CASE
            WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
        END = %(departmentId) s
    )
    AND (
        CAST(%(zoneId) s AS TEXT) IS NULL
        OR t.cod_zona = %(zoneId) s
    )
    AND (
        CAST(%(storeFormat) s AS TEXT) IS NULL
        OR t.formato = %(storeFormat) s
    )
    AND (
        CAST(%(channelId) s AS TEXT) IS NULL
        OR c.cod_canal = %(channelId) s
    )
GROUP BY
    1,
    2,
    3
ORDER BY
    1,
    3 NULLS LAST;