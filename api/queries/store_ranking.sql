WITH store_sales AS (
    SELECT
        v.tienda_sk,
        SUM(v.valor_neto) AS net_sales,
        SUM(v.numero_facturas) AS invoice_count,
        SUM(v.unidades) AS units_sold

    FROM dw.agg_tickets_hora_canal AS v

    INNER JOIN dw.dim_fecha AS f
        ON v.fecha_sk = f.fecha_sk

    INNER JOIN dw.dim_tienda AS t
        ON v.tienda_sk = t.tienda_sk

    INNER JOIN dw.dim_canal AS c
        ON v.canal_sk = c.canal_sk

    WHERE f.fecha BETWEEN %(startDate)s AND %(endDate)s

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
        )

    GROUP BY v.tienda_sk
),

ranking AS (
    SELECT
        t.cod_tienda AS "storeId",
        t.nombre AS "storeName",

        CASE
            WHEN t.cod_municipio_dane ~ '^[0-9]{5}$'
            THEN LEFT(t.cod_municipio_dane, 2)
        END AS "departmentId",

        NULLIF(TRIM(t.departamento), '') AS "departmentName",

        CASE
            WHEN t.cod_municipio_dane ~ '^[0-9]{5}$'
            THEN t.cod_municipio_dane
        END AS "municipalityId",

        NULLIF(TRIM(t.municipio), '') AS "municipalityName",

        CASE
            WHEN t.latitud BETWEEN -90 AND 90
                AND t.longitud BETWEEN -180 AND 180
            THEN t.latitud
        END AS "latitude",

        CASE
            WHEN t.latitud BETWEEN -90 AND 90
                AND t.longitud BETWEEN -180 AND 180
            THEN t.longitud
        END AS "longitude",

        NULLIF(TRIM(t.cod_zona), '') AS "zoneId",
        NULLIF(TRIM(t.formato), '') AS "storeFormat",

        s.net_sales AS "netSales",
        s.invoice_count AS "invoiceCount",
        s.units_sold AS "unitsSold",

        CASE
            WHEN t.area_venta_m2 >= 0
            THEN t.area_venta_m2
        END AS "salesAreaM2",

        CASE
            WHEN t.area_venta_m2 > 0
            THEN s.net_sales / t.area_venta_m2
        END AS "salesPerM2",

        CASE
            WHEN m.meta_venta >= 0
            THEN m.meta_venta
        END AS "salesTarget",

        CASE
            WHEN m.meta_venta > 0
            THEN 100 * s.net_sales / m.meta_venta
        END AS "achievementPercent"

    FROM store_sales AS s

    INNER JOIN dw.dim_tienda AS t
        ON s.tienda_sk = t.tienda_sk

    LEFT JOIN dw.dim_fecha AS mf
        ON mf.fecha = CAST(%(targetMonth)s AS DATE)

    LEFT JOIN dw.fact_metas AS m
        ON m.tienda_sk = s.tienda_sk
        AND m.fecha_sk = mf.fecha_sk
)

SELECT *
FROM ranking

ORDER BY
    CASE
        WHEN %(sortBy)s = 'netSales'
        THEN "netSales"
        WHEN %(sortBy)s = 'salesPerM2'
        THEN "salesPerM2"
    END DESC NULLS LAST,

    "storeId" ASC

LIMIT CAST(%(limit)s AS INTEGER);