-- Esquema serving v0 basado en la diapositiva 11.
-- No incluye fact_ventas ni fact_pagos (se quedan en Gold/S3).
-- Claves sustitutas estables de Gold y referencias a las dimensiones.
-- IF NOT EXISTS no actualiza objetos ya creados: para este v0, si el DDL cambia,
-- aplicar en una rama/proyecto de prueba limpio o migrar explícitamente.
CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE IF NOT EXISTS dw.dim_fecha (
    fecha_sk INTEGER PRIMARY KEY,
    fecha DATE NOT NULL UNIQUE,
    anio SMALLINT NOT NULL,
    trimestre SMALLINT NOT NULL,
    mes SMALLINT NOT NULL,
    nombre_mes VARCHAR(12) NOT NULL,
    semana_iso SMALLINT NOT NULL,
    dia_semana SMALLINT NOT NULL,
    nombre_dia VARCHAR(12) NOT NULL,
    es_fin_semana BOOLEAN NOT NULL,
    es_festivo BOOLEAN NOT NULL,
    nombre_festivo VARCHAR(60)
);

CREATE TABLE IF NOT EXISTS dw.dim_hora (
    hora_sk SMALLINT PRIMARY KEY CHECK (hora_sk BETWEEN 0 AND 23),
    hora_etiqueta CHAR(5) NOT NULL,
    franja VARCHAR(10) NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.dim_canal (
    canal_sk BIGINT PRIMARY KEY,
    cod_canal VARCHAR NOT NULL UNIQUE,
    nombre VARCHAR NOT NULL,
    es_digital BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.dim_medio_pago (
    medio_pago_sk BIGINT PRIMARY KEY,
    cod_medio_pago VARCHAR NOT NULL UNIQUE,
    nombre VARCHAR NOT NULL,
    tipo VARCHAR(12) NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.dim_tienda (
    tienda_sk BIGINT PRIMARY KEY,
    cod_tienda VARCHAR(10) NOT NULL UNIQUE,
    nombre VARCHAR NOT NULL,
    formato VARCHAR NOT NULL,
    estado VARCHAR NOT NULL,
    fecha_apertura DATE,
    fecha_cierre DATE,
    area_venta_m2 NUMERIC(8,2),
    num_cajas SMALLINT,
    cod_zona VARCHAR NOT NULL,
    zona VARCHAR NOT NULL,
    gerente_zona VARCHAR,
    cod_municipio_dane VARCHAR NOT NULL,
    municipio VARCHAR NOT NULL,
    departamento VARCHAR NOT NULL,
    region VARCHAR NOT NULL,
    latitud NUMERIC(9,6),
    longitud NUMERIC(9,6)
);

CREATE TABLE IF NOT EXISTS dw.dim_tienda_horario (
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    dia_semana SMALLINT NOT NULL,
    hora_apertura TIME,
    hora_cierre TIME,
    es_24h BOOLEAN NOT NULL,
    PRIMARY KEY (tienda_sk, dia_semana)
);

CREATE TABLE IF NOT EXISTS dw.dim_producto (
    producto_sk BIGINT PRIMARY KEY,
    sku VARCHAR(12) NOT NULL UNIQUE,
    ean13 VARCHAR,
    descripcion VARCHAR NOT NULL,
    categoria VARCHAR(60) NOT NULL,
    subcategoria VARCHAR(60) NOT NULL,
    marca VARCHAR NOT NULL,
    es_marca_propia BOOLEAN NOT NULL,
    unidad_medida VARCHAR NOT NULL,
    es_granel BOOLEAN NOT NULL,
    tarifa_iva NUMERIC(4,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS dw.dim_cliente (
    cliente_sk BIGINT PRIMARY KEY,
    cliente_hash CHAR(64) NOT NULL UNIQUE,
    tipo_documento VARCHAR NOT NULL,
    tipo_persona VARCHAR NOT NULL,
    genero VARCHAR,
    rango_edad VARCHAR,
    municipio VARCHAR,
    departamento VARCHAR,
    autoriza_datos BOOLEAN NOT NULL
);

-- Miembro especial para ventas sin cliente identificado (D6/D8).
-- cliente_hash reservado: 64 ceros; los dos tipos quedan como NA.
INSERT INTO dw.dim_cliente (
    cliente_sk, cliente_hash, tipo_documento, tipo_persona, autoriza_datos
) VALUES (
    -1, '0000000000000000000000000000000000000000000000000000000000000000',
    'NA', 'NA', FALSE
)
ON CONFLICT (cliente_sk) DO NOTHING;

CREATE TABLE IF NOT EXISTS dw.fact_metas (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    CHECK (fecha_sk % 100 = 1),
    meta_venta NUMERIC(16,2) NOT NULL,
    PRIMARY KEY (fecha_sk, tienda_sk)
);

CREATE TABLE IF NOT EXISTS dw.agg_ventas_dia (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk BIGINT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    categoria VARCHAR(60) NOT NULL,
    unidades NUMERIC(10,3) NOT NULL,
    valor_bruto NUMERIC(14,2) NOT NULL,
    descuento NUMERIC(14,2) NOT NULL,
    iva NUMERIC(14,2) NOT NULL,
    valor_neto NUMERIC(14,2) NOT NULL,
    PRIMARY KEY (fecha_sk, tienda_sk, canal_sk, categoria)
);

CREATE TABLE IF NOT EXISTS dw.agg_ventas_hora (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    hora_sk SMALLINT NOT NULL REFERENCES dw.dim_hora(hora_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    valor_neto NUMERIC(14,2) NOT NULL,
    unidades NUMERIC(10,3) NOT NULL,
    numero_facturas BIGINT NOT NULL,
    PRIMARY KEY (fecha_sk, hora_sk, tienda_sk)
);

CREATE TABLE IF NOT EXISTS dw.agg_pagos_dia (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    medio_pago_sk BIGINT NOT NULL REFERENCES dw.dim_medio_pago(medio_pago_sk),
    valor NUMERIC(14,2) NOT NULL,
    numero_pagos BIGINT NOT NULL,
    PRIMARY KEY (fecha_sk, tienda_sk, medio_pago_sk)
);

CREATE TABLE IF NOT EXISTS dw.agg_marcas_dia (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk BIGINT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    marca VARCHAR NOT NULL,
    es_marca_propia BOOLEAN NOT NULL,
    valor_neto NUMERIC(14,2) NOT NULL,
    PRIMARY KEY (fecha_sk, tienda_sk, canal_sk, marca, es_marca_propia)
);

CREATE TABLE IF NOT EXISTS dw.agg_tickets_hora_canal (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    hora_sk SMALLINT NOT NULL REFERENCES dw.dim_hora(hora_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk BIGINT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    valor_neto NUMERIC(14,2) NOT NULL,
    unidades NUMERIC(10,3) NOT NULL,
    numero_facturas BIGINT NOT NULL,
    PRIMARY KEY (fecha_sk, hora_sk, tienda_sk, canal_sk)
);

CREATE TABLE IF NOT EXISTS dw.agg_pagos_dia_canal (
    fecha_sk INTEGER NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    tienda_sk BIGINT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk BIGINT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    medio_pago_sk BIGINT NOT NULL REFERENCES dw.dim_medio_pago(medio_pago_sk),
    valor NUMERIC(14,2) NOT NULL,
    numero_pagos BIGINT NOT NULL,
    PRIMARY KEY (fecha_sk, tienda_sk, canal_sk, medio_pago_sk)
);
