SELECT
    m.cod_medio_pago AS "paymentMethodId",
    m.nombre AS "paymentMethodName",
    SUM(v.valor) AS "paidAmount"
FROM
    dw.agg_pagos_dia_canal v
    JOIN dw.dim_fecha f USING(fecha_sk)
    JOIN dw.dim_tienda t USING(tienda_sk)
    JOIN dw.dim_canal c USING(canal_sk)
    JOIN dw.dim_medio_pago m USING(medio_pago_sk)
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
    2
ORDER BY
    3 DESC,
    1;