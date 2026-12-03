-- =====================================================================
-- Sonido Líder v3.2 · Roles y permisos (ejecución MANUAL en pgAdmin)
-- =====================================================================
-- La aplicación NO ejecuta este archivo. Lo corre una sola vez el administrador
-- de la base, conectado como superusuario (postgres) a la base sonido_lider,
-- DESPUÉS de haber iniciado la aplicación al menos una vez (para que existan las tablas).
--
-- Roles:
--   sonido_app      → usuario con el que se conecta la aplicación en producción.
--                     Lee y escribe datos, pero no puede crear ni borrar tablas.
--   sonido_lectura  → consultas y reportes (solo SELECT), por ejemplo desde pgAdmin.
--
-- IMPORTANTE:
--   * Cambia 'CAMBIAR_ESTA_CLAVE' por contraseñas largas antes de ejecutar.
--     No guardes las contraseñas reales en este archivo ni en GitHub.
--   * Con sonido_app, pon DB_AUTO_MIGRAR=0 en el .env: ese usuario no puede
--     modificar la estructura. Las migraciones se corren con el usuario dueño
--     (por ejemplo: python crear_admin.py con el DATABASE_URL del dueño).
-- =====================================================================

-- 1. Crear los roles (si ya existen, se omite)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sonido_app') THEN
        CREATE ROLE sonido_app LOGIN PASSWORD 'CAMBIAR_ESTA_CLAVE';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sonido_lectura') THEN
        CREATE ROLE sonido_lectura LOGIN PASSWORD 'CAMBIAR_ESTA_CLAVE';
    END IF;
END
$$;

-- 2. Nadie más que los roles autorizados puede conectarse a la base
REVOKE ALL ON DATABASE sonido_lider FROM PUBLIC;
GRANT CONNECT ON DATABASE sonido_lider TO sonido_app, sonido_lectura;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO sonido_app, sonido_lectura;

-- 3. Aplicación: CRUD de datos, uso de secuencias y ejecución de funciones/procedimiento
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sonido_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sonido_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO sonido_app;
GRANT EXECUTE ON PROCEDURE sp_cambiar_estado(BIGINT, VARCHAR, VARCHAR, TEXT) TO sonido_app;
-- La aplicación nunca modifica el registro de migraciones
REVOKE INSERT, UPDATE, DELETE ON schema_migrations FROM sonido_app;

-- 4. Reportes: solo lectura (tablas y vistas), sin acceso a usuarios ni a intentos de acceso
GRANT SELECT ON ALL TABLES IN SCHEMA public TO sonido_lectura;
REVOKE SELECT ON usuarios, intentos_login FROM sonido_lectura;

-- 5. Tablas que se creen en el futuro heredan los mismos permisos
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sonido_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO sonido_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO sonido_lectura;

-- Comprobación: lista de permisos por tabla
-- SELECT grantee, table_name, string_agg(privilege_type, ', ')
-- FROM information_schema.role_table_grants
-- WHERE grantee IN ('sonido_app', 'sonido_lectura') GROUP BY 1, 2 ORDER BY 1, 2;
