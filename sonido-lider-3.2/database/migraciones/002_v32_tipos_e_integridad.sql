-- =====================================================================
-- Migración 002 · Sonido Líder v3.1 → v3.2
-- =====================================================================
-- Solo corre en bases creadas con la v3.1, una vez (queda en schema_migrations).
-- Una instalación nueva ya nace con estos tipos y restricciones (schema_postgresql.sql)
-- y la registra como aplicada sin ejecutarla.
--
-- Cambios:
--   1. Fechas y horas guardadas como TEXT pasan a DATE, TIME y TIMESTAMP.
--   2. Claves foráneas INTEGER pasan a BIGINT (mismo tipo que las claves primarias).
--   3. Dinero pasa a NUMERIC(12,2); textos con límite pasan a VARCHAR(n).
--   4. Nuevas restricciones CHECK (banderas 0/1, stock dañado, km de tarifas, totales).
--   5. Se eliminan columnas sin uso: eventos_cotizaciones.id_paquete_base y clientes.notas.
-- Requisito: no deben existir vistas sobre estas columnas (objetos_bd.sql se crea después).
-- =====================================================================

-- 5. Columnas sin uso
ALTER TABLE eventos_cotizaciones DROP COLUMN IF EXISTS id_paquete_base;
ALTER TABLE clientes DROP COLUMN IF EXISTS notas;

-- 1. Fechas y horas. Se quita primero el DEFAULT de texto, que no se puede convertir.
ALTER TABLE eventos_cotizaciones
    ALTER COLUMN fecha_solicitud DROP DEFAULT,
    ALTER COLUMN hora_inicio DROP DEFAULT,
    ALTER COLUMN hora_inicio DROP NOT NULL,
    ALTER COLUMN hora_fin DROP DEFAULT,
    ALTER COLUMN hora_fin DROP NOT NULL;
ALTER TABLE eventos_cotizaciones
    ALTER COLUMN fecha_solicitud TYPE TIMESTAMP(0) USING fecha_solicitud::timestamp(0),
    ALTER COLUMN fecha_evento    TYPE DATE         USING fecha_evento::date,
    ALTER COLUMN hora_inicio     TYPE TIME(0)      USING NULLIF(hora_inicio, '')::time(0),
    ALTER COLUMN hora_fin        TYPE TIME(0)      USING NULLIF(hora_fin, '')::time(0);
ALTER TABLE eventos_cotizaciones ALTER COLUMN fecha_solicitud SET DEFAULT LOCALTIMESTAMP(0);

ALTER TABLE imagenes ALTER COLUMN creada DROP DEFAULT;
ALTER TABLE imagenes ALTER COLUMN creada TYPE TIMESTAMP(0) USING creada::timestamp(0);
ALTER TABLE imagenes ALTER COLUMN creada SET DEFAULT LOCALTIMESTAMP(0);

ALTER TABLE usuarios ALTER COLUMN creado DROP DEFAULT;
ALTER TABLE usuarios ALTER COLUMN creado TYPE TIMESTAMP(0) USING creado::timestamp(0);
ALTER TABLE usuarios ALTER COLUMN creado SET DEFAULT LOCALTIMESTAMP(0);

ALTER TABLE historial_cotizacion ALTER COLUMN fecha DROP DEFAULT;
ALTER TABLE historial_cotizacion ALTER COLUMN fecha TYPE TIMESTAMP(0) USING fecha::timestamp(0);
ALTER TABLE historial_cotizacion ALTER COLUMN fecha SET DEFAULT LOCALTIMESTAMP(0);

-- 2 y 3. Claves foráneas, dinero y textos con límite (left() evita fallar con datos antiguos largos)
ALTER TABLE categorias ALTER COLUMN nombre TYPE VARCHAR(60) USING left(nombre, 60);

ALTER TABLE items
    ALTER COLUMN id_categoria    TYPE BIGINT,
    ALTER COLUMN id_imagen       TYPE BIGINT,
    ALTER COLUMN nombre          TYPE VARCHAR(120) USING left(nombre, 120),
    ALTER COLUMN precio_unitario TYPE NUMERIC(12,2);

ALTER TABLE paquetes
    ALTER COLUMN id_imagen   TYPE BIGINT,
    ALTER COLUMN nombre      TYPE VARCHAR(100) USING left(nombre, 100),
    ALTER COLUMN precio_base TYPE NUMERIC(12,2);

ALTER TABLE paquete_detalles
    ALTER COLUMN id_paquete TYPE BIGINT,
    ALTER COLUMN id_item    TYPE BIGINT;

ALTER TABLE clientes
    ALTER COLUMN nombre_completo TYPE VARCHAR(150) USING left(nombre_completo, 150),
    ALTER COLUMN telefono        TYPE VARCHAR(20)  USING left(telefono, 20);

ALTER TABLE eventos_cotizaciones
    ALTER COLUMN id_cliente       TYPE BIGINT,
    ALTER COLUMN direccion_evento TYPE VARCHAR(255) USING left(direccion_evento, 255),
    ALTER COLUMN localidad        TYPE VARCHAR(120) USING left(localidad, 120),
    ALTER COLUMN referencia_lugar TYPE VARCHAR(255) USING left(referencia_lugar, 255),
    ALTER COLUMN tipo_evento      TYPE VARCHAR(80)  USING left(tipo_evento, 80),
    ALTER COLUMN montaje          TYPE VARCHAR(10),
    ALTER COLUMN estado           TYPE VARCHAR(20),
    ALTER COLUMN token            TYPE VARCHAR(40),
    ALTER COLUMN total_estimado   TYPE NUMERIC(12,2);

ALTER TABLE cotizacion_detalles
    ALTER COLUMN id_cotizacion   TYPE BIGINT,
    ALTER COLUMN id_item         TYPE BIGINT,
    ALTER COLUMN precio_unitario TYPE NUMERIC(12,2);

ALTER TABLE cotizacion_paquetes
    ALTER COLUMN id_cotizacion   TYPE BIGINT,
    ALTER COLUMN id_paquete      TYPE BIGINT,
    ALTER COLUMN nombre          TYPE VARCHAR(100) USING left(nombre, 100),
    ALTER COLUMN precio_unitario TYPE NUMERIC(12,2);

ALTER TABLE cotizacion_conceptos
    ALTER COLUMN id_cotizacion TYPE BIGINT,
    ALTER COLUMN tipo          TYPE VARCHAR(15),
    ALTER COLUMN descripcion   TYPE VARCHAR(200) USING left(descripcion, 200),
    ALTER COLUMN monto         TYPE NUMERIC(12,2),
    ALTER COLUMN nota          TYPE VARCHAR(300) USING left(nota, 300);

ALTER TABLE historial_cotizacion
    ALTER COLUMN id_cotizacion TYPE BIGINT,
    ALTER COLUMN usuario       TYPE VARCHAR(40) USING left(usuario, 40);

ALTER TABLE tarifas
    ALTER COLUMN tipo     TYPE VARCHAR(15),
    ALTER COLUMN nombre   TYPE VARCHAR(120) USING left(nombre, 120),
    ALTER COLUMN km_desde TYPE NUMERIC(8,2),
    ALTER COLUMN km_hasta TYPE NUMERIC(8,2),
    ALTER COLUMN monto    TYPE NUMERIC(12,2);

ALTER TABLE servicios_adicionales
    ALTER COLUMN nombre      TYPE VARCHAR(120) USING left(nombre, 120),
    ALTER COLUMN descripcion TYPE VARCHAR(300) USING left(descripcion, 300),
    ALTER COLUMN precio      TYPE NUMERIC(12,2);

ALTER TABLE galeria
    ALTER COLUMN id_imagen   TYPE BIGINT,
    ALTER COLUMN titulo      TYPE VARCHAR(100) USING left(titulo, 100),
    ALTER COLUMN descripcion TYPE VARCHAR(300) USING left(descripcion, 300);

ALTER TABLE usuarios
    ALTER COLUMN usuario TYPE VARCHAR(40) USING left(usuario, 40),
    ALTER COLUMN rol     TYPE VARCHAR(10);

ALTER TABLE intentos_login ALTER COLUMN ip TYPE VARCHAR(45) USING left(ip, 45);
ALTER TABLE configuracion ALTER COLUMN clave TYPE VARCHAR(40);

-- 4. Restricciones CHECK nuevas (los datos de la v3.1 ya las cumplen: la app las validaba)
ALTER TABLE imagenes  ADD CONSTRAINT ck_imagenes_dimensiones CHECK (ancho > 0 AND alto > 0);
ALTER TABLE items     ADD CONSTRAINT ck_items_activo CHECK (activo IN (0, 1));
ALTER TABLE items     ADD CONSTRAINT ck_items_danado CHECK (stock_danado <= stock_disponible);
ALTER TABLE paquetes  ADD CONSTRAINT ck_paquetes_activo CHECK (activo IN (0, 1));
ALTER TABLE eventos_cotizaciones ADD CONSTRAINT ck_cot_total CHECK (total_estimado >= 0);
ALTER TABLE cotizacion_detalles  ADD CONSTRAINT ck_cotdet_precio CHECK (precio_unitario >= 0);
ALTER TABLE cotizacion_conceptos ADD CONSTRAINT ck_cotcon_incluido CHECK (incluido IN (0, 1));
ALTER TABLE tarifas   ADD CONSTRAINT ck_tarifas_activa CHECK (activa IN (0, 1));
ALTER TABLE tarifas   ADD CONSTRAINT ck_tarifas_km CHECK (
    (km_desde IS NULL OR km_desde >= 0) AND (km_hasta IS NULL OR km_hasta >= 0)
    AND (km_desde IS NULL OR km_hasta IS NULL OR km_hasta >= km_desde));
ALTER TABLE servicios_adicionales ADD CONSTRAINT ck_servicios_activo CHECK (activo IN (0, 1));
ALTER TABLE galeria   ADD CONSTRAINT ck_galeria_activa CHECK (activa IN (0, 1));
ALTER TABLE usuarios  ADD CONSTRAINT ck_usuarios_activo CHECK (activo IN (0, 1));
