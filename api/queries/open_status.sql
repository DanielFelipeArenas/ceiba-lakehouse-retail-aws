SELECT
    t.cod_tienda AS "storeId",
    t.nombre AS "storeName",
CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END AS "departmentId",
    NULLIF(TRIM(t.departamento), '') AS "departmentName",
    t.cod_zona AS "zoneId",
    t.formato AS "storeFormat",
    t.estado,
    t.fecha_apertura,
    t.fecha_cierre,
    h.dia_semana,
    h.hora_apertura,
    h.hora_cierre,
    h.es_24h
FROM
    dw.dim_tienda t
    LEFT JOIN dw.dim_tienda_horario h USING(tienda_sk)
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
    AND (
        CAST(%(storeId) s AS TEXT) IS NULL
        OR t.cod_tienda = %(storeId) s
    )
ORDER BY
    t.nombre,
    t.cod_tienda,
    h.dia_semana;