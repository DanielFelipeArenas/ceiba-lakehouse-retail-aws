SELECT
    100 * COALESCE(
        SUM(v.valor_neto) FILTER (
            WHERE
                v.es_marca_propia
        ),
        0
    ) / NULLIF(SUM(v.valor_neto), 0) AS share
FROM
    dw.agg_marcas_dia v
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
    );