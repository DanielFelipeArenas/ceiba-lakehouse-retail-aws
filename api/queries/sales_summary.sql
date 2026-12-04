SELECT
    'COP' AS "currency",

    COUNT(*) > 0 AS "hasData",

    COALESCE(SUM(v.valor_neto), 0) AS "netSales",

    COALESCE(SUM(v.numero_facturas), 0) AS "invoiceCount",

    SUM(v.valor_neto)
        / NULLIF(SUM(v.numero_facturas), 0)
        AS "averageTicket",

    SUM(v.unidades)
        / NULLIF(SUM(v.numero_facturas), 0)
        AS "unitsPerTicket"

FROM dw.agg_tickets_hora_canal AS v

INNER JOIN dw.dim_fecha AS f
    ON v.fecha_sk = f.fecha_sk

INNER JOIN dw.dim_tienda AS t
    ON v.tienda_sk = t.tienda_sk

INNER JOIN dw.dim_canal AS c
    ON v.canal_sk = c.canal_sk

WHERE
    f.fecha BETWEEN %(startDate)s AND %(endDate)s

    AND (
        CAST(%(departmentId)s AS TEXT) IS NULL
        OR (
            t.cod_municipio_dane ~ '^[0-9]{5}$'
            AND LEFT(t.cod_municipio_dane, 2) = %(departmentId)s
        )
    )

    AND (
        CAST(%(zoneId)s AS TEXT) IS NULL
        OR t.cod_zona = %(zoneId)s
    )

    AND (
        CAST(%(storeFormat)s AS TEXT) IS NULL
        OR t.formato = %(storeFormat)s
    )

    AND (
        CAST(%(channelId)s AS TEXT) IS NULL
        OR c.cod_canal = %(channelId)s
    );