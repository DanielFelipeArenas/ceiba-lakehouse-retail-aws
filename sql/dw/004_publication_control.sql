-- Ejecutar una vez en el DW antes de activar el pipeline con --publication-id.
CREATE TABLE IF NOT EXISTS dw.control_publicacion (
    singleton boolean PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    ejecucion text NOT NULL,
    snapshot_ms bigint NOT NULL,
    fecha_corte date NOT NULL
);
