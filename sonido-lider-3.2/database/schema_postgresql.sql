-- =====================================================================
-- Sonido Líder v3.2 · Esquema PostgreSQL (tablas, restricciones e índices)
-- =====================================================================
-- Se ejecuta automáticamente desde db.py en cada arranque. Es idempotente:
-- CREATE ... IF NOT EXISTS no toca tablas que ya existen.
--
-- Orden de inicialización (db.migrar):
--   1. Este archivo: tablas, restricciones e índices.
--   2. database/migraciones/NNN_*.sql: cambios de versión, una sola vez
--      (registro en schema_migrations). Solo corren en bases ya existentes.
--   3. database/objetos_bd.sql: funciones, procedimiento, triggers y vistas.
--
-- Convenciones:
--   * Claves primarias BIGSERIAL; claves foráneas BIGINT (mismo tipo que la PK).
--   * Dinero en NUMERIC(12,2) (bolivianos con 2 decimales, sin errores de redondeo).
--   * Banderas activo/activa/incluido: INTEGER con CHECK (0 = no, 1 = sí).
--   * Restricciones nuevas con nombre propio (ck_*, ix_*) para identificarlas.
-- =====================================================================

-- ---------------------------------------------------------------- catálogo
CREATE TABLE IF NOT EXISTS categorias (
    id_categoria BIGSERIAL PRIMARY KEY,
    nombre       VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS imagenes (
    id_imagen BIGSERIAL PRIMARY KEY,
    datos     BYTEA NOT NULL,                 -- WebP grande (hasta 2560 px)
    miniatura BYTEA NOT NULL,                 -- WebP reducida (hasta 1600 px)
    ancho     INTEGER NOT NULL,
    alto      INTEGER NOT NULL,
    creada    TIMESTAMP(0) NOT NULL DEFAULT LOCALTIMESTAMP(0),
    CONSTRAINT ck_imagenes_dimensiones CHECK (ancho > 0 AND alto > 0)
);

CREATE TABLE IF NOT EXISTS items (
    id_item          BIGSERIAL PRIMARY KEY,
    id_categoria     BIGINT NOT NULL REFERENCES categorias(id_categoria) ON DELETE RESTRICT,
    nombre           VARCHAR(120) NOT NULL,
    descripcion      TEXT,
    precio_unitario  NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (precio_unitario >= 0),
    stock_disponible INTEGER NOT NULL DEFAULT 1 CHECK (stock_disponible >= 0),  -- unidades totales
    stock_danado     INTEGER NOT NULL DEFAULT 0 CHECK (stock_danado >= 0),      -- unidades fuera de servicio
    activo           INTEGER NOT NULL DEFAULT 1,
    id_imagen        BIGINT REFERENCES imagenes(id_imagen) ON DELETE SET NULL,
    CONSTRAINT ck_items_activo CHECK (activo IN (0, 1)),
    CONSTRAINT ck_items_danado CHECK (stock_danado <= stock_disponible)
);

CREATE TABLE IF NOT EXISTS paquetes (
    id_paquete  BIGSERIAL PRIMARY KEY,
    nombre      VARCHAR(100) NOT NULL,
    descripcion TEXT,
    precio_base NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (precio_base >= 0),
    activo      INTEGER NOT NULL DEFAULT 1,
    id_imagen   BIGINT REFERENCES imagenes(id_imagen) ON DELETE SET NULL,
    CONSTRAINT ck_paquetes_activo CHECK (activo IN (0, 1))
);

-- Relación N:M entre paquetes e items (composición del paquete)
CREATE TABLE IF NOT EXISTS paquete_detalles (
    id_paquete BIGINT NOT NULL REFERENCES paquetes(id_paquete) ON DELETE CASCADE,
    id_item    BIGINT NOT NULL REFERENCES items(id_item) ON DELETE RESTRICT,
    cantidad   INTEGER NOT NULL CHECK (cantidad > 0),
    PRIMARY KEY (id_paquete, id_item)
);

-- ---------------------------------------------------------------- clientes y cotizaciones
CREATE TABLE IF NOT EXISTS clientes (
    id_cliente      BIGSERIAL PRIMARY KEY,
    nombre_completo VARCHAR(150) NOT NULL,
    telefono        VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos_cotizaciones (
    id_cotizacion    BIGSERIAL PRIMARY KEY,
    id_cliente       BIGINT NOT NULL REFERENCES clientes(id_cliente) ON DELETE RESTRICT,
    fecha_solicitud  TIMESTAMP(0) NOT NULL DEFAULT LOCALTIMESTAMP(0),
    fecha_evento     DATE NOT NULL,
    hora_inicio      TIME(0),                 -- obligatoria en la tienda; NULL solo en registros antiguos
    hora_fin         TIME(0),                 -- opcional (el evento puede terminar pasada la medianoche)
    direccion_evento VARCHAR(255) NOT NULL,
    localidad        VARCHAR(120) NOT NULL DEFAULT '',
    referencia_lugar VARCHAR(255) NOT NULL DEFAULT '',
    tipo_evento      VARCHAR(80),
    observaciones    TEXT,
    notas_admin      TEXT,
    montaje          VARCHAR(10) NOT NULL DEFAULT 'consultar'
        CHECK (montaje IN ('si', 'no', 'consultar')),
    total_estimado   NUMERIC(12,2) NOT NULL DEFAULT 0,  -- lo mantiene el trigger trg_total_*
    estado           VARCHAR(20) NOT NULL DEFAULT 'pendiente'
        CHECK (estado IN ('pendiente', 'en_revision', 'cotizada', 'aprobada', 'rechazada', 'finalizada')),
    token            VARCHAR(40),             -- enlace privado de la proforma PDF
    CONSTRAINT ck_cot_total CHECK (total_estimado >= 0)
);

-- Equipos sueltos de una cotización (precio copiado al momento de cotizar)
CREATE TABLE IF NOT EXISTS cotizacion_detalles (
    id_cotizacion   BIGINT NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    id_item         BIGINT NOT NULL REFERENCES items(id_item) ON DELETE RESTRICT,
    cantidad        INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (id_cotizacion, id_item),
    CONSTRAINT ck_cotdet_precio CHECK (precio_unitario >= 0)
);

-- Paquetes de una cotización. Guarda nombre, contenido y precio del momento
-- (desnormalización intencional: la proforma no cambia si luego se edita el paquete).
CREATE TABLE IF NOT EXISTS cotizacion_paquetes (
    id              BIGSERIAL PRIMARY KEY,
    id_cotizacion   BIGINT NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    id_paquete      BIGINT REFERENCES paquetes(id_paquete) ON DELETE SET NULL,
    nombre          VARCHAR(100) NOT NULL,
    contenido       TEXT NOT NULL DEFAULT '',
    cantidad        INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(12,2) NOT NULL CHECK (precio_unitario >= 0)
);

-- Transporte, instalación y otros servicios, SIEMPRE separados del precio de equipos.
-- monto NULL = «por cotizar»: no se suma al total y la cotización queda parcial.
CREATE TABLE IF NOT EXISTS cotizacion_conceptos (
    id_concepto   BIGSERIAL PRIMARY KEY,
    id_cotizacion BIGINT NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    tipo          VARCHAR(15) NOT NULL CHECK (tipo IN ('transporte', 'instalacion', 'otro')),
    descripcion   VARCHAR(200) NOT NULL,
    monto         NUMERIC(12,2) CHECK (monto IS NULL OR monto >= 0),
    incluido      INTEGER NOT NULL DEFAULT 1,
    nota          VARCHAR(300) NOT NULL DEFAULT '',
    CONSTRAINT ck_cotcon_incluido CHECK (incluido IN (0, 1))
);

CREATE TABLE IF NOT EXISTS historial_cotizacion (
    id            BIGSERIAL PRIMARY KEY,
    id_cotizacion BIGINT NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    fecha         TIMESTAMP(0) NOT NULL DEFAULT LOCALTIMESTAMP(0),
    usuario       VARCHAR(40),                -- usuario del panel o 'cliente'
    detalle       TEXT NOT NULL
);

-- ---------------------------------------------------------------- tarifas y servicios
CREATE TABLE IF NOT EXISTS tarifas (
    id_tarifa BIGSERIAL PRIMARY KEY,
    tipo      VARCHAR(15) NOT NULL CHECK (tipo IN ('transporte', 'instalacion')),
    nombre    VARCHAR(120) NOT NULL,
    km_desde  NUMERIC(8,2),
    km_hasta  NUMERIC(8,2),
    monto     NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (monto >= 0),
    activa    INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT ck_tarifas_activa CHECK (activa IN (0, 1)),
    CONSTRAINT ck_tarifas_km CHECK (
        (km_desde IS NULL OR km_desde >= 0) AND (km_hasta IS NULL OR km_hasta >= 0)
        AND (km_desde IS NULL OR km_hasta IS NULL OR km_hasta >= km_desde))
);

CREATE TABLE IF NOT EXISTS servicios_adicionales (
    id_servicio BIGSERIAL PRIMARY KEY,
    nombre      VARCHAR(120) NOT NULL,
    descripcion VARCHAR(300) NOT NULL DEFAULT '',
    precio      NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (precio >= 0),
    activo      INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT ck_servicios_activo CHECK (activo IN (0, 1))
);

-- ---------------------------------------------------------------- galería, usuarios y sistema
CREATE TABLE IF NOT EXISTS galeria (
    id_foto     BIGSERIAL PRIMARY KEY,
    id_imagen   BIGINT NOT NULL REFERENCES imagenes(id_imagen) ON DELETE CASCADE,
    titulo      VARCHAR(100) NOT NULL DEFAULT '',
    descripcion VARCHAR(300) NOT NULL DEFAULT '',
    orden       INTEGER NOT NULL DEFAULT 0,
    activa      INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT ck_galeria_activa CHECK (activa IN (0, 1))
);

CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario BIGSERIAL PRIMARY KEY,
    usuario    VARCHAR(40) NOT NULL UNIQUE,
    clave_hash TEXT NOT NULL,                 -- hash de werkzeug (nunca la contraseña)
    rol        VARCHAR(10) NOT NULL DEFAULT 'operador' CHECK (rol IN ('admin', 'operador')),
    activo     INTEGER NOT NULL DEFAULT 1,
    creado     TIMESTAMP(0) NOT NULL DEFAULT LOCALTIMESTAMP(0),
    CONSTRAINT ck_usuarios_activo CHECK (activo IN (0, 1))
);

-- Intentos fallidos de acceso (bloqueo de 15 minutos tras 5 fallos por IP).
-- fecha en segundos desde 1970 (epoch), comparada directamente con time.time() en Python.
CREATE TABLE IF NOT EXISTS intentos_login (
    id    BIGSERIAL PRIMARY KEY,
    ip    VARCHAR(45) NOT NULL,               -- 45 caracteres cubre IPv6
    fecha DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS configuracion (
    clave VARCHAR(40) PRIMARY KEY,
    valor TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    aplicado_en TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------- índices
-- Búsquedas frecuentes y columnas de claves foráneas (PostgreSQL no indexa las FK solo).
CREATE INDEX IF NOT EXISTS ix_clientes_tel   ON clientes(telefono);
CREATE INDEX IF NOT EXISTS ix_items_cat      ON items(id_categoria);
CREATE INDEX IF NOT EXISTS ix_paqdet_item    ON paquete_detalles(id_item);
CREATE INDEX IF NOT EXISTS ix_cot_cliente    ON eventos_cotizaciones(id_cliente);
CREATE INDEX IF NOT EXISTS ix_cot_estado     ON eventos_cotizaciones(estado);
CREATE INDEX IF NOT EXISTS ix_cot_fecha      ON eventos_cotizaciones(fecha_evento);
CREATE UNIQUE INDEX IF NOT EXISTS ix_cot_token ON eventos_cotizaciones(token);
CREATE INDEX IF NOT EXISTS ix_cotdet_item    ON cotizacion_detalles(id_item);
CREATE INDEX IF NOT EXISTS ix_cotpaq_cot     ON cotizacion_paquetes(id_cotizacion);
CREATE INDEX IF NOT EXISTS ix_cotcon_cot     ON cotizacion_conceptos(id_cotizacion);
CREATE INDEX IF NOT EXISTS ix_hist_cot       ON historial_cotizacion(id_cotizacion);
CREATE INDEX IF NOT EXISTS ix_galeria_img    ON galeria(id_imagen);
CREATE INDEX IF NOT EXISTS ix_intentos_ip    ON intentos_login(ip);
