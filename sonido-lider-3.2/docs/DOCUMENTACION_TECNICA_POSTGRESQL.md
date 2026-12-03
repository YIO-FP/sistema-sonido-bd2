# Sonido Líder v3.2 – Documentación técnica PostgreSQL

## Objetivo

Sonido Líder usa PostgreSQL como motor de persistencia y pgAdmin 4 como herramienta visual de administración. La v3.2 completa el modelo de datos con tipos correctos, restricciones, funciones, procedimiento almacenado, triggers, vistas, roles y migraciones versionadas.

## Arquitectura

- Frontend: HTML/Jinja2, CSS y JavaScript.
- Backend: Python + Flask (`app.py` público, `admin.py` panel, `cotizacion.py` reglas de cotización, `proforma.py` PDF).
- Acceso a datos: `db.py` con psycopg2.
- Base de datos: PostgreSQL 14 o superior.
- Administración: pgAdmin 4.
- PDF: ReportLab. Imágenes: Pillow (WebP guardado en la base como BYTEA).
- Servidor de producción: Gunicorn.

## Conexión

`db.py` lee `DATABASE_URL` del `.env` o del entorno. Si falta, la aplicación se detiene con un mensaje claro. Cada petición abre una conexión (`get_db`) y la cierra al terminar (`cerrar_db`). `autocommit` está desactivado: cada operación se confirma con `commit()` o se deshace con `rollback()`.

Las consultas del código usan `?` como marcador de parámetro y `db.py` lo convierte a `%s` (formato de psycopg2). Los parámetros nunca se concatenan en el SQL, lo que evita la inyección SQL.

## Inicialización y migraciones

Al iniciar, `db.iniciar_bd()` ejecuta `migrar()` (salvo con `DB_AUTO_MIGRAR=0`) y después `sembrar()`:

1. `database/schema_postgresql.sql`: 18 tablas, claves, CHECK e índices. Usa `CREATE ... IF NOT EXISTS`, así que se puede repetir.
2. Migraciones de `database/migraciones/`, por número de versión, una sola vez cada una. `schema_migrations` registra las aplicadas.
   - Una base nueva ya nace con la estructura final: registra la migración sin ejecutarla.
   - Una base de la v3.1 ejecuta `002_v32_tipos_e_integridad.sql`, que convierte tipos y conserva los datos.
3. `database/objetos_bd.sql`: funciones, procedimiento, triggers y vistas (`CREATE OR REPLACE`).
4. `sembrar()`: configuración que falte. Equipos y paquetes de ejemplo solo con el catálogo vacío. Fotos iniciales solo con la galería vacía.

Los pasos 1 a 3 forman una sola transacción.

## Modelo de datos (18 tablas)

| Grupo | Tablas |
|---|---|
| Catálogo | `categorias`, `items`, `paquetes`, `paquete_detalles`, `imagenes` |
| Cotizaciones | `clientes`, `eventos_cotizaciones`, `cotizacion_detalles`, `cotizacion_paquetes`, `cotizacion_conceptos`, `historial_cotizacion` |
| Tarifas | `tarifas`, `servicios_adicionales` |
| Sitio y seguridad | `galeria`, `usuarios`, `intentos_login`, `configuracion` |
| Sistema | `schema_migrations` |

Reglas principales:

- **Estados de una cotización:** `pendiente → en_revision → cotizada → aprobada | rechazada → finalizada`.
- **`monto` NULL en `cotizacion_conceptos`** significa «por cotizar»: no se suma al total y la cotización es parcial.
- **Precios copiados.** `cotizacion_detalles` y `cotizacion_paquetes` guardan el precio del momento de cotizar. Es una desnormalización intencional: la proforma no cambia si luego se edita el catálogo.
- **Borrado (`ON DELETE`):**
  - `CASCADE`: detalles, conceptos e historial de una cotización; detalles de un paquete; fotos de la galería.
  - `RESTRICT`: categorías con equipos, equipos usados en paquetes o cotizaciones, clientes con cotizaciones.
  - `SET NULL`: imagen de equipos y paquetes; paquete de catálogo en `cotizacion_paquetes`.

## Objetos de base de datos

| Objeto | Descripción |
|---|---|
| `fn_total_cotizacion(id)` | Total de una cotización según la regla de «por cotizar». |
| `fn_conceptos_pendientes(id)` | Conceptos incluidos sin monto. |
| `sp_cambiar_estado(...)` | Cambia el estado y registra el historial. Lo llama `admin.py` con `CALL`. |
| `trg_total_detalles`, `trg_total_paquetes`, `trg_total_conceptos` | Mantienen `eventos_cotizaciones.total_estimado`. |
| `trg_validar_estado` | Impide «cotizada»/«aprobada» con costos pendientes (`check_violation`). |
| `v_stock_items`, `v_resumen_cotizaciones`, `v_paquetes_valor` | Consultas de inventario, cotizaciones y paquetes para reportes en pgAdmin. |

## Transacciones y concurrencia

`POST /api/cotizar` registra una solicitud en una sola transacción:

1. Lee los paquetes y los equipos pedidos con `SELECT ... FOR UPDATE`. Así bloquea esas filas de `items` y dos solicitudes simultáneas no validan el stock a la vez.
2. Valida el stock libre (total menos dañado).
3. Inserta o actualiza el cliente, la cotización, sus equipos, paquetes, conceptos «por cotizar» y el historial.
4. Hace `commit`. Ante cualquier error, `rollback`: no queda nada a medias.

El stock se valida contra el inventario total. La reserva por fecha (calendario) es trabajo futuro.

## Respaldo

`respaldo.py` usa `pg_dump` en formato custom. Requiere PostgreSQL Client Tools y `pg_dump` en PATH. Guarda los archivos en `data/respaldos` y conserva los últimos 14.

Restauración:
```bash
pg_restore --clean --if-exists --no-owner --dbname="$DATABASE_URL" archivo.dump
```

## Seguridad

- Credenciales solo en `.env`, excluido de git. Plantilla en `.env.example`.
- Contraseñas guardadas como hash (werkzeug). Bloqueo de 15 minutos tras 5 intentos fallidos por IP (`intentos_login`).
- Formularios del panel protegidos con token CSRF. Roles `admin` y `operador`.
- `database/roles_seguridad.sql` (manual) crea dos roles:
  - `sonido_app`: lee y escribe datos, sin poder cambiar la estructura;
  - `sonido_lectura`: solo lectura, sin acceso a `usuarios`.
- En producción: `SECRET_KEY` fuerte, HTTPS, `PRODUCCION=1`, rol `sonido_app` con `DB_AUTO_MIGRAR=0`. No usar el superusuario `postgres`.
- Restringir pgAdmin a administradores y guardar los respaldos fuera del servidor.

## Migración de datos SQLite antiguos

`migrar_sqlite_a_postgres.py` copia datos de una base SQLite anterior (`data/sonido_lider.db`) a PostgreSQL. No es automática: se ejecuta a mano, exige tablas destino vacías y ajusta las secuencias. Hay que validar conteos y relaciones antes de usarla en producción.

## Pruebas

Realizadas en PostgreSQL 17 (detalle en `CAMBIOS_V3.2.md`): instalación nueva, actualización desde la v3.1, restricciones, páginas, cotización, PDF, panel, triggers, procedimiento y vistas.

Pendientes:

- Respaldo y restauración con `pg_dump`.
- Concurrencia real con varios clientes.
- Acceso desde otros equipos de la LAN.
- Despliegue con SSL.
