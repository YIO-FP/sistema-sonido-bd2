-- =====================================================================
-- Sonido Líder v3.2 · Objetos de base de datos
-- Funciones, procedimiento almacenado, triggers y vistas.
-- =====================================================================
-- db.py lo ejecuta en cada arranque, después del esquema y las migraciones.
-- Es idempotente: CREATE OR REPLACE y DROP TRIGGER IF EXISTS.
-- =====================================================================


-- ---------------------------------------------------------------- funciones

-- Total de una cotización: equipos + paquetes + conceptos incluidos que ya tienen monto.
-- Un concepto con monto NULL está «por cotizar» y NO se suma (regla de negocio central).
CREATE OR REPLACE FUNCTION fn_total_cotizacion(p_id BIGINT)
RETURNS NUMERIC(12,2)
LANGUAGE sql STABLE AS $$
    SELECT (
          COALESCE((SELECT SUM(d.cantidad * d.precio_unitario)
                    FROM cotizacion_detalles d WHERE d.id_cotizacion = p_id), 0)
        + COALESCE((SELECT SUM(p.cantidad * p.precio_unitario)
                    FROM cotizacion_paquetes p WHERE p.id_cotizacion = p_id), 0)
        + COALESCE((SELECT SUM(k.monto)
                    FROM cotizacion_conceptos k
                    WHERE k.id_cotizacion = p_id AND k.incluido = 1 AND k.monto IS NOT NULL), 0)
    )::NUMERIC(12,2);
$$;

-- Cantidad de conceptos incluidos que siguen «por cotizar» (monto NULL).
CREATE OR REPLACE FUNCTION fn_conceptos_pendientes(p_id BIGINT)
RETURNS INTEGER
LANGUAGE sql STABLE AS $$
    SELECT COUNT(*)::INTEGER FROM cotizacion_conceptos
    WHERE id_cotizacion = p_id AND incluido = 1 AND monto IS NULL;
$$;


-- ---------------------------------------------------------------- procedimiento almacenado

-- Cambia el estado de una cotización y deja constancia en el historial, en la misma transacción.
-- Lo usa el panel administrativo (admin.py). La validación de estados la hace trg_validar_estado.
CREATE OR REPLACE PROCEDURE sp_cambiar_estado(
    p_id      BIGINT,
    p_estado  VARCHAR,
    p_usuario VARCHAR,
    p_detalle TEXT
)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE eventos_cotizaciones SET estado = p_estado WHERE id_cotizacion = p_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'La cotización % no existe', p_id;
    END IF;
    INSERT INTO historial_cotizacion (id_cotizacion, usuario, detalle)
    VALUES (p_id, p_usuario, p_detalle);
END;
$$;


-- ---------------------------------------------------------------- triggers

-- 1) Recalcula eventos_cotizaciones.total_estimado cada vez que cambian equipos,
--    paquetes o conceptos de una cotización (también si se editan desde pgAdmin).
CREATE OR REPLACE FUNCTION trg_fn_recalcular_total()
RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_id BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_id := OLD.id_cotizacion;
    ELSE
        v_id := NEW.id_cotizacion;
    END IF;
    UPDATE eventos_cotizaciones
       SET total_estimado = fn_total_cotizacion(v_id)
     WHERE id_cotizacion = v_id;
    RETURN NULL;  -- trigger AFTER: el valor de retorno se ignora
END;
$$;

DROP TRIGGER IF EXISTS trg_total_detalles ON cotizacion_detalles;
CREATE TRIGGER trg_total_detalles
    AFTER INSERT OR UPDATE OR DELETE ON cotizacion_detalles
    FOR EACH ROW EXECUTE FUNCTION trg_fn_recalcular_total();

DROP TRIGGER IF EXISTS trg_total_paquetes ON cotizacion_paquetes;
CREATE TRIGGER trg_total_paquetes
    AFTER INSERT OR UPDATE OR DELETE ON cotizacion_paquetes
    FOR EACH ROW EXECUTE FUNCTION trg_fn_recalcular_total();

DROP TRIGGER IF EXISTS trg_total_conceptos ON cotizacion_conceptos;
CREATE TRIGGER trg_total_conceptos
    AFTER INSERT OR UPDATE OR DELETE ON cotizacion_conceptos
    FOR EACH ROW EXECUTE FUNCTION trg_fn_recalcular_total();

-- 2) Impide marcar una cotización como «cotizada» o «aprobada» mientras tenga
--    conceptos por cotizar: no se puede presentar como precio final.
CREATE OR REPLACE FUNCTION trg_fn_validar_estado()
RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.estado IN ('cotizada', 'aprobada')
       AND fn_conceptos_pendientes(NEW.id_cotizacion) > 0 THEN
        RAISE EXCEPTION 'La cotización % tiene costos por cotizar; no puede quedar como «%»',
            NEW.id_cotizacion, NEW.estado
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_estado ON eventos_cotizaciones;
CREATE TRIGGER trg_validar_estado
    BEFORE UPDATE OF estado ON eventos_cotizaciones
    FOR EACH ROW EXECUTE FUNCTION trg_fn_validar_estado();


-- ---------------------------------------------------------------- vistas

-- Inventario: unidades libres por equipo (total menos dañadas).
CREATE OR REPLACE VIEW v_stock_items AS
SELECT i.id_item,
       c.nombre AS categoria,
       i.nombre,
       i.precio_unitario,
       i.stock_disponible AS stock_total,
       i.stock_danado,
       GREATEST(i.stock_disponible - i.stock_danado, 0) AS stock_libre,
       i.activo
FROM items i
JOIN categorias c ON c.id_categoria = i.id_categoria;

-- Resumen de cotizaciones con totales desglosados y si están completas o parciales.
CREATE OR REPLACE VIEW v_resumen_cotizaciones AS
SELECT e.id_cotizacion,
       e.fecha_solicitud,
       e.fecha_evento,
       cl.nombre_completo AS cliente,
       cl.telefono,
       e.estado,
       COALESCE((SELECT SUM(d.cantidad * d.precio_unitario) FROM cotizacion_detalles d
                 WHERE d.id_cotizacion = e.id_cotizacion), 0)
     + COALESCE((SELECT SUM(p.cantidad * p.precio_unitario) FROM cotizacion_paquetes p
                 WHERE p.id_cotizacion = e.id_cotizacion), 0) AS total_equipos,
       COALESCE((SELECT SUM(k.monto) FROM cotizacion_conceptos k
                 WHERE k.id_cotizacion = e.id_cotizacion AND k.incluido = 1
                   AND k.monto IS NOT NULL), 0) AS total_conceptos,
       e.total_estimado AS total_general,
       fn_conceptos_pendientes(e.id_cotizacion) AS conceptos_pendientes,
       fn_conceptos_pendientes(e.id_cotizacion) = 0 AS completa
FROM eventos_cotizaciones e
JOIN clientes cl ON cl.id_cliente = e.id_cliente;

-- Paquetes: precio de venta frente al valor de sus equipos por separado (descuento).
CREATE OR REPLACE VIEW v_paquetes_valor AS
SELECT p.id_paquete,
       p.nombre,
       p.precio_base,
       COALESCE(SUM(pd.cantidad * i.precio_unitario), 0) AS valor_equipos,
       COALESCE(SUM(pd.cantidad * i.precio_unitario), 0) - p.precio_base AS descuento,
       COALESCE(SUM(pd.cantidad), 0) AS unidades,
       p.activo
FROM paquetes p
LEFT JOIN paquete_detalles pd ON pd.id_paquete = p.id_paquete
LEFT JOIN items i ON i.id_item = pd.id_item
GROUP BY p.id_paquete, p.nombre, p.precio_base, p.activo;
