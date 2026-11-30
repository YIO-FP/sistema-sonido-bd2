-- Sonido Líder · esquema SQLite (v1). Se aplica automáticamente desde db.py
CREATE TABLE IF NOT EXISTS categorias (
    id_categoria BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS imagenes (
    id_imagen BIGSERIAL PRIMARY KEY,
    datos BYTEA NOT NULL,
    miniatura BYTEA NOT NULL,
    ancho INTEGER NOT NULL,
    alto INTEGER NOT NULL,
    creada TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS clientes (
    id_cliente BIGSERIAL PRIMARY KEY,
    nombre_completo TEXT NOT NULL,
    telefono TEXT NOT NULL,
    notas TEXT
);
CREATE INDEX IF NOT EXISTS ix_clientes_tel ON clientes(telefono);
CREATE TABLE IF NOT EXISTS items (
    id_item BIGSERIAL PRIMARY KEY,
    id_categoria INTEGER NOT NULL REFERENCES categorias(id_categoria) ON DELETE RESTRICT,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    precio_unitario NUMERIC NOT NULL DEFAULT 0 CHECK (precio_unitario >= 0),
    stock_disponible INTEGER NOT NULL DEFAULT 1 CHECK (stock_disponible >= 0),
    stock_danado INTEGER NOT NULL DEFAULT 0 CHECK (stock_danado >= 0),
    activo INTEGER NOT NULL DEFAULT 1,
    id_imagen INTEGER REFERENCES imagenes(id_imagen) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_items_cat ON items(id_categoria);
CREATE TABLE IF NOT EXISTS paquetes (
    id_paquete BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    precio_base NUMERIC NOT NULL DEFAULT 0 CHECK (precio_base >= 0),
    activo INTEGER NOT NULL DEFAULT 1,
    id_imagen INTEGER REFERENCES imagenes(id_imagen) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS paquete_detalles (
    id_paquete INTEGER NOT NULL REFERENCES paquetes(id_paquete) ON DELETE CASCADE,
    id_item INTEGER NOT NULL REFERENCES items(id_item) ON DELETE RESTRICT,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    PRIMARY KEY (id_paquete, id_item)
);
CREATE TABLE IF NOT EXISTS eventos_cotizaciones (
    id_cotizacion BIGSERIAL PRIMARY KEY,
    id_cliente INTEGER NOT NULL REFERENCES clientes(id_cliente) ON DELETE RESTRICT,
    id_paquete_base INTEGER REFERENCES paquetes(id_paquete) ON DELETE SET NULL,
    fecha_solicitud TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_evento TEXT NOT NULL,
    direccion_evento TEXT NOT NULL,
    tipo_evento TEXT,
    observaciones TEXT,
    notas_admin TEXT,
    total_estimado NUMERIC NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (estado IN ('pendiente','en_revision','cotizada','aprobada','rechazada','finalizada'))
);
CREATE INDEX IF NOT EXISTS ix_cot_estado ON eventos_cotizaciones(estado);
CREATE INDEX IF NOT EXISTS ix_cot_fecha ON eventos_cotizaciones(fecha_evento);
CREATE TABLE IF NOT EXISTS cotizacion_detalles (
    id_cotizacion INTEGER NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    id_item INTEGER NOT NULL REFERENCES items(id_item) ON DELETE RESTRICT,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC NOT NULL,
    PRIMARY KEY (id_cotizacion, id_item)
);
CREATE TABLE IF NOT EXISTS historial_cotizacion (
    id BIGSERIAL PRIMARY KEY,
    id_cotizacion INTEGER NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    fecha TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario TEXT,
    detalle TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS galeria (
    id_foto BIGSERIAL PRIMARY KEY,
    id_imagen INTEGER NOT NULL REFERENCES imagenes(id_imagen) ON DELETE CASCADE,
    titulo TEXT NOT NULL DEFAULT '',
    descripcion TEXT NOT NULL DEFAULT '',
    orden INTEGER NOT NULL DEFAULT 0,
    activa INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario BIGSERIAL PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE,
    clave_hash TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'operador' CHECK (rol IN ('admin','operador')),
    activo INTEGER NOT NULL DEFAULT 1,
    creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS intentos_login (
    id BIGSERIAL PRIMARY KEY,
    ip TEXT NOT NULL,
    fecha DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS configuracion (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL DEFAULT ''
);


-- Sonido Líder · migración 2: transporte, instalación y servicios SIEMPRE separados del precio de equipos.
-- Datos de ubicación y horario del evento
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS localidad TEXT NOT NULL DEFAULT '';
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS referencia_lugar TEXT NOT NULL DEFAULT '';
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS hora_inicio TEXT NOT NULL DEFAULT '';
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS hora_fin TEXT NOT NULL DEFAULT '';
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS montaje TEXT NOT NULL DEFAULT 'consultar'
    CHECK (montaje IN ('si','no','consultar'));
-- Enlace privado (no adivinable) para descargar la proforma en PDF
ALTER TABLE eventos_cotizaciones ADD COLUMN IF NOT EXISTS token TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS ix_cot_token ON eventos_cotizaciones(token);

-- Paquetes elegidos en una cotización (precio fijado al momento de cotizar)
CREATE TABLE IF NOT EXISTS cotizacion_paquetes (
    id BIGSERIAL PRIMARY KEY,
    id_cotizacion INTEGER NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    id_paquete INTEGER REFERENCES paquetes(id_paquete) ON DELETE SET NULL,
    nombre TEXT NOT NULL,
    contenido TEXT NOT NULL DEFAULT '',
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC NOT NULL CHECK (precio_unitario >= 0)
);
CREATE INDEX IF NOT EXISTS ix_cotpaq_cot ON cotizacion_paquetes(id_cotizacion);

-- Conceptos aparte de los equipos. monto NULL = «por cotizar» (pendiente: NO se suma al total).
CREATE TABLE IF NOT EXISTS cotizacion_conceptos (
    id_concepto BIGSERIAL PRIMARY KEY,
    id_cotizacion INTEGER NOT NULL REFERENCES eventos_cotizaciones(id_cotizacion) ON DELETE CASCADE,
    tipo TEXT NOT NULL CHECK (tipo IN ('transporte','instalacion','otro')),
    descripcion TEXT NOT NULL,
    monto NUMERIC CHECK (monto IS NULL OR monto >= 0),
    incluido INTEGER NOT NULL DEFAULT 1,
    nota TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_cotcon_cot ON cotizacion_conceptos(id_cotizacion);

-- Tarifas administrables según distancia o ubicación
CREATE TABLE IF NOT EXISTS tarifas (
    id_tarifa BIGSERIAL PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('transporte','instalacion')),
    nombre TEXT NOT NULL,
    km_desde NUMERIC,
    km_hasta NUMERIC,
    monto NUMERIC NOT NULL DEFAULT 0 CHECK (monto >= 0),
    activa INTEGER NOT NULL DEFAULT 1
);

-- Servicios adicionales que el administrador puede sumar a una cotización
CREATE TABLE IF NOT EXISTS servicios_adicionales (
    id_servicio BIGSERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    precio NUMERIC NOT NULL DEFAULT 0 CHECK (precio >= 0),
    activo INTEGER NOT NULL DEFAULT 1
);

-- Cotizaciones anteriores aún abiertas: transporte queda «por cotizar» (no se les inventa un costo)
INSERT INTO cotizacion_conceptos (id_cotizacion, tipo, descripcion, monto, incluido)
SELECT id_cotizacion, 'transporte',
       'Transporte de equipos, traslado del personal técnico e ida hasta el lugar del evento', NULL, 1
FROM eventos_cotizaciones c
WHERE c.estado IN ('pendiente','en_revision')
  AND NOT EXISTS (
      SELECT 1 FROM cotizacion_conceptos cc
      WHERE cc.id_cotizacion = c.id_cotizacion AND cc.tipo = 'transporte'
  );
