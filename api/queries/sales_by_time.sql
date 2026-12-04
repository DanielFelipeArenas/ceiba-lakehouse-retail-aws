SELECT
    t.cod_tienda AS "storeId",
    t.nombre AS "storeName",
CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END AS "departmentId",
    NULLIF(TRIM(t.departamento), '') AS "departmentName",
    EXTRACT(
        ISODOW
        FROM
            f.fecha
    ) :: int AS "dayOfWeek",
    v.hora_sk AS hour,
CASE
        WHEN f.es_festivo THEN 'holiday'
        ELSE 'regular'
    END AS "dayType",
    SUM(v.valor_neto) AS "netSales"
FROM
    dw.agg_tickets_hora_canal v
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
    AND (
        CAST(%(storeId) s AS TEXT) IS NULL
        OR t.cod_tienda = %(storeId) s
    )
    AND (
        CAST(%(dayType) s AS TEXT) IS NULL
        OR CASE
            WHEN f.es_festivo THEN 'holiday'
            ELSE 'regular'
        END = %(dayType) s
    )
GROUP BY
    1,
    2,
    3,
    4,
    5,
    6,
    7
ORDER BY
    1,
    5,
    6,
    7;