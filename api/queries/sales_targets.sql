WITH s AS (
    SELECT
        v.tienda_sk,
        SUM(v.valor_neto) sales
    FROM
        dw.agg_ventas_dia v
        JOIN dw.dim_fecha f USING(fecha_sk)
    WHERE
        f.fecha BETWEEN %(startDate) s
        AND %(endDate) s
    GROUP BY
        1
),
m AS (
    SELECT
        v.tienda_sk,
        v.meta_venta target
    FROM
        dw.fact_metas v
        JOIN dw.dim_fecha f USING(fecha_sk)
    WHERE
        f.fecha = %(startDate) s
)
SELECT
    t.cod_tienda AS "storeId",
    t.nombre AS "storeName",
CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END AS "departmentId",
    NULLIF(TRIM(t.departamento), '') AS "departmentName",
    CAST(%(month) s AS TEXT) AS month,
    COALESCE(s.sales, 0) AS "netSales",
CASE
        WHEN m.target >= 0 THEN m.target
    END AS "salesTarget",
CASE
        WHEN m.target > 0 THEN 100 * COALESCE(s.sales, 0) / m.target
    END AS "achievementPercent"
FROM
    s FULL
    JOIN m USING(tienda_sk)
    JOIN dw.dim_tienda t ON t.tienda_sk = COALESCE(s.tienda_sk, m.tienda_sk)
WHERE
    (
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
ORDER BY
    "netSales" DESC,
    "storeId";