# Sonido Líder v3.2 – Cambios respecto a la v3.1

La v3.2 no cambia pantallas ni flujo comercial. Corrige y completa la **base de datos** y limpia el repositorio.

## 1. Tipos de datos

| Columna(s) | v3.1 | v3.2 |
|---|---|---|
| `eventos_cotizaciones.fecha_evento` | TEXT | DATE |
| `eventos_cotizaciones.hora_inicio`, `hora_fin` | TEXT (`''` si vacía) | TIME(0) (NULL si vacía) |
| `fecha_solicitud`, `historial_cotizacion.fecha`, `imagenes.creada`, `usuarios.creado` | TEXT | TIMESTAMP(0) |
| Precios y montos | NUMERIC sin precisión | NUMERIC(12,2) |
| Kilómetros de tarifas | NUMERIC | NUMERIC(8,2) |
| Claves foráneas | INTEGER | BIGINT (igual que las claves primarias BIGSERIAL) |
| Nombres, teléfono, dirección, etc. | TEXT | VARCHAR(n) con el mismo límite que valida la aplicación |

Con TEXT, la base aceptaba fechas como `'mañana'` u horas como `'25:99'`. Ahora PostgreSQL las rechaza.

## 2. Restricciones nuevas

- `ck_*_activo`, `ck_galeria_activa`, `ck_tarifas_activa`, `ck_cotcon_incluido`: banderas solo 0 o 1.
- `ck_items_danado`: las unidades dañadas no superan las unidades totales.
- `ck_tarifas_km`: kilómetros no negativos y `km_hasta >= km_desde`.
- `ck_cot_total`, `ck_cotdet_precio`: totales y precios no negativos.
- `ck_imagenes_dimensiones`: ancho y alto positivos.

## 3. Índices nuevos

Índices en claves foráneas que PostgreSQL no crea solo: `ix_cot_cliente`, `ix_paqdet_item`, `ix_cotdet_item`, `ix_hist_cot`, `ix_galeria_img`. También `ix_intentos_ip` para el control de intentos de acceso.

## 4. Columnas eliminadas

- `eventos_cotizaciones.id_paquete_base`: siempre quedaba vacía; la reemplaza la tabla `cotizacion_paquetes`.
- `clientes.notas`: no se usaba en ninguna pantalla.

## 5. Objetos de base de datos (`database/objetos_bd.sql`)

| Objeto | Tipo | Función |
|---|---|---|
| `fn_total_cotizacion(id)` | Función | Total = equipos + paquetes + conceptos incluidos con monto. Lo «por cotizar» (NULL) no suma. |
| `fn_conceptos_pendientes(id)` | Función | Cuenta conceptos incluidos sin monto. |
| `sp_cambiar_estado(id, estado, usuario, detalle)` | Procedimiento | Cambia el estado y escribe el historial en una misma transacción. Lo usa el panel. |
| `trg_total_detalles`, `trg_total_paquetes`, `trg_total_conceptos` | Triggers AFTER | Recalculan `total_estimado` al cambiar equipos, paquetes o conceptos, también desde pgAdmin. |
| `trg_validar_estado` | Trigger BEFORE | Rechaza «cotizada» o «aprobada» si quedan costos por cotizar. |
| `v_stock_items` | Vista | Stock total, dañado y libre por equipo. |
| `v_resumen_cotizaciones` | Vista | Totales desglosados y si la cotización está completa o parcial. |
| `v_paquetes_valor` | Vista | Precio del paquete frente al valor de sus equipos (descuento). |

## 6. Migraciones versionadas

- `db.migrar()` ejecuta: tablas (`schema_postgresql.sql`), luego las migraciones pendientes de `database/migraciones/`, luego `objetos_bd.sql`. Todo en una transacción.
- `schema_migrations` registra cada versión aplicada: 1 = v3.1, 2 = v3.2.
- Una base de la v3.1 se convierte sola con `002_v32_tipos_e_integridad.sql`, conservando sus datos.
- Una base nueva ya nace con la estructura final y registra la migración sin ejecutarla.

## 7. Errores corregidos

- **Concepto borrado que reaparecía.** En la v3.1, `schema_postgresql.sql` terminaba con un `INSERT` que corría en cada arranque. Si el administrador eliminaba el transporte de una cotización pendiente, volvía a aparecer al reiniciar el servidor. Se eliminó ese `INSERT`.
- **Semilla con nombres duplicados.** `datos_iniciales.sql` tenía `ON CONFLICT DO NOTHING` sin clave única en `items` y `paquetes`, así que no evitaba duplicados. Ahora la semilla solo corre con equipos y paquetes vacíos.
- **Usuario duplicado.** Crear un usuario repetido dejaba la transacción abortada. Ahora se hace `rollback`.
- **`secret.key` en la carpeta versionada.** Se generaba en `database/`. Ahora va a `data/`, que está excluida de git.

## 8. Código

- Se quitaron las traducciones SQLite → PostgreSQL de `db.py` (`BEGIN IMMEDIATE`, `INSERT OR REPLACE`, `INSERT OR IGNORE`, `MAX` → `GREATEST`). Las consultas usan SQL nativo de PostgreSQL (`ON CONFLICT`, `GREATEST`, `ILIKE`, `CALL`). Solo se mantiene el cambio del marcador `?` a `%s`.
- `import psycopg2 as sqlite3` → `import psycopg2`.
- El total de la cotización lo mantiene la base (triggers); Python solo lo lee.
- `migrar_sqlite_a_postgres.py` ignora las columnas eliminadas y pasa las horas vacías a NULL.
- `HOST` configurable en `.env` para probar en la red local (LAN).

## 9. Repositorio

- Eliminados `__pycache__/*.pyc`, `database/esquema_tablas.sql` (esquema antiguo contradictorio) y los archivos vacíos `schema.sql` y `migracion_2.sql`.
- Nuevos: `.gitignore`, `.env.example`, `database/objetos_bd.sql`, `database/roles_seguridad.sql`, `database/migraciones/`.

## 10. Pruebas realizadas

Se probó en PostgreSQL 17 en dos escenarios:

- **Base vacía:** instalación desde cero.
- **Base de la v3.1 con datos:** actualización automática a la 3.2.

En ambos pasaron:

- Tipos de datos y restricciones.
- Todas las páginas públicas y del panel.
- Solicitud de cotización con stock suficiente e insuficiente.
- Proforma PDF.
- Login.
- Edición de conceptos (total recalculado por trigger).
- Cambios de estado con el procedimiento y bloqueo por trigger.
- Paquetes, tarifas y usuarios.
- Reinicio sin duplicar datos.
- Consulta de las vistas.

También se probó `roles_seguridad.sql`: `sonido_lectura` no puede leer `usuarios` y `sonido_app` no puede borrar tablas.

No se probaron `respaldo.py` (requiere `pg_dump` instalado), `crear_admin.py` (es interactivo) ni `migrar_sqlite_a_postgres.py` con una base SQLite real.
