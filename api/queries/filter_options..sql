SELECT
    'zones' AS kind,
    cod_zona AS id,
    MIN(zona) AS name
FROM
    dw.dim_tienda
WHERE
    TRIM(cod_zona) <> ''
GROUP BY
    cod_zona
UNION
ALL
SELECT
    'departments',
CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END,
    MIN(departamento)
FROM
    dw.dim_tienda t
WHERE
    CASE
        WHEN t.cod_municipio_dane ~ '^[0-9]{5}$' THEN LEFT(t.cod_municipio_dane, 2)
    END IS NOT NULL
GROUP BY
    2
UNION
ALL
SELECT
    DISTINCT 'storeFormats',
    formato,
    formato
FROM
    dw.dim_tienda
WHERE
    TRIM(formato) <> ''
UNION
ALL
SELECT
    'channels',
    cod_canal,
    nombre
FROM
    dw.dim_canal
ORDER BY
    1,
    2;