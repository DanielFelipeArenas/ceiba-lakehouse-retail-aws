-- Ejecutar como el propietario de las tablas de dw.
-- Cree api_ro mediante SQL, no desde la consola de roles/API/CLI de Neon.
-- Escriba la contraseña real únicamente en la sesión SQL y no la guarde aquí.
-- Ejemplo para ejecutar manualmente en Neon SQL Editor (sin guardar la consulta):
-- CREATE ROLE api_ro LOGIN PASSWORD '<CONTRASENA_ESCRITA_SOLO_EN_LA_SESION>';
-- Sustituya neondb si el nombre de la base del proyecto es diferente.
GRANT CONNECT ON DATABASE neondb TO api_ro;
GRANT USAGE ON SCHEMA dw TO api_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA dw TO api_ro;

-- Para que api_ro lea también las tablas futuras, el propietario que aplique
-- los CREATE TABLE debe ejecutar este ALTER DEFAULT PRIVILEGES en la base.
ALTER DEFAULT PRIVILEGES IN SCHEMA dw
    GRANT SELECT ON TABLES TO api_ro;
