# Sonido Líder V3 – Documentación técnica PostgreSQL

## Objetivo

Adaptar Sonido Líder V3 para utilizar PostgreSQL como motor de persistencia y pgAdmin 4 como herramienta visual de administración, conservando las interfaces y el flujo comercial de la V3.

## Arquitectura

- Frontend: HTML/Jinja2, CSS y JavaScript.
- Backend: Python + Flask.
- Base de datos: PostgreSQL.
- Driver: psycopg2.
- Administración DB: pgAdmin 4.
- PDF: ReportLab.
- Servidor de producción: Gunicorn/WSGI.
- Despliegue: cualquier proveedor compatible con Python/Flask y acceso a PostgreSQL; no se fija un proveedor único.

## Conexión

`db.py` lee `DATABASE_URL`. La aplicación falla explícitamente si no está configurada, para evitar crear silenciosamente una base SQLite alternativa.

El adaptador `ConnectionCompat` permite mantener temporalmente el estilo de consultas heredado (`?`, `fetchone`, `lastrowid`) mientras se migra el código a consultas PostgreSQL nativas. La compatibilidad debe considerarse una capa transitoria: nuevas consultas deben escribirse con parámetros `%s` y transacciones explícitas, o migrarse a SQLAlchemy en una etapa futura.

## Esquema

`database/schema_postgresql.sql` contiene el esquema consolidado derivado de `schema.sql` y `migracion_2.sql` de SQLite V3, convertido a tipos PostgreSQL:
- `BIGSERIAL` para claves autoincrementales.
- `BYTEA` para imágenes binarias.
- `DOUBLE PRECISION` para fechas/tiempos numéricos de intentos de login.
- Restricciones CHECK, claves foráneas e índices.

`database/schema.sql` y `database/migracion_2.sql` quedan identificados como históricos SQLite para evitar ejecutarlos por error.

## Tablas

Se conservan las tablas de:
- `categorias`
- `imagenes`
- `clientes`
- `items`
- `paquetes`
- `paquete_detalles`
- `eventos_cotizaciones`
- `cotizacion_detalles`
- `historial_cotizacion`
- `galeria`
- `usuarios`
- `intentos_login`
- `configuracion`
- `cotizacion_paquetes`
- `cotizacion_conceptos`
- `tarifas`
- `servicios_adicionales`

## Inicialización

Al iniciar la aplicación:
1. Se conecta usando `DATABASE_URL`.
2. Ejecuta el esquema PostgreSQL consolidado.
3. Registra versión de esquema en `schema_migrations`.
4. Inserta configuración inicial que falte.
5. Inserta equipos/paquetes semilla solo si no hay equipos.
6. Inserta fotografías iniciales si la galería está vacía.

Los scripts de semilla deben ser idempotentes y revisarse antes de ejecutarlos sobre una base con datos reales.

## Integridad y concurrencia

El envío de solicitudes bloquea las filas de inventario consultadas con `SELECT ... FOR UPDATE` mientras valida stock y registra la solicitud. El objetivo es reducir solicitudes simultáneas que excedan el inventario. Las pruebas de concurrencia deben verificar este comportamiento en PostgreSQL.

## Respaldo

`respaldo.py` utiliza `pg_dump` en formato custom. Requiere instalar PostgreSQL Client Tools y disponer de `pg_dump` en PATH. Mantiene los últimos 14 archivos en `data/respaldos` por defecto.

Restauración:
```bash
pg_restore --clean --if-exists --no-owner --dbname="$DATABASE_URL" archivo.dump
```

## Seguridad

- No guardar credenciales en el repositorio.
- Usar `SECRET_KEY` fuerte y distinta en producción.
- Activar HTTPS y `PRODUCCION=1` en producción.
- Limitar el usuario PostgreSQL de la aplicación a los permisos necesarios.
- No usar el superusuario `postgres` para la aplicación en producción.
- Restringir pgAdmin a administradores autorizados.
- Mantener backups cifrados y fuera del servidor principal.

## Migración de datos SQLite existentes

Esta adaptación crea el esquema PostgreSQL y conserva la carga semilla de la aplicación. No importa automáticamente datos existentes de un archivo SQLite real. Si el equipo ya tiene una base `data/sonido_lider.db` con clientes, cotizaciones, usuarios o fotografías que desea conservar, se debe ejecutar una migración de datos específica y validar conteos y relaciones antes de cambiar a producción.

## Pruebas obligatorias

- Inicialización en una base PostgreSQL vacía.
- Re-ejecución de inicialización sin duplicar datos.
- Login y roles.
- CRUD de fotos, equipos, paquetes, tarifas y cotizaciones.
- Generación/descarga de proforma PDF.
- Stock simultáneo con transacciones concurrentes.
- Respaldo y restauración.
- Despliegue externo con SSL y almacenamiento persistente.
