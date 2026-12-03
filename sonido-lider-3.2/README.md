# Sonido Líder v3.2 – PostgreSQL

Plataforma Flask con tres interfaces: página principal (`/`), tienda (`/tienda`) y panel privado (`/admin`). Utiliza **PostgreSQL** como base de datos y puede administrarse visualmente desde **pgAdmin 4**.

La versión 3.2 corrige y completa la base de datos de la 3.1: tipos de datos correctos, restricciones nuevas, migraciones versionadas, funciones, procedimiento almacenado, triggers, vistas y roles. Detalle en `docs/CAMBIOS_V3.2.md`.

## Funcionalidad comercial

- La tienda muestra precios exactos de equipos y paquetes.
- El cliente configura su pedido, indica fecha, horario y ubicación, y genera una proforma PDF.
- La solicitud se continúa por WhatsApp. La tienda no procesa pagos.
- El enlace normal de WhatsApp no adjunta el PDF automáticamente: el cliente debe descargarlo y adjuntarlo al chat.
- Transporte, traslado, montaje, desmontaje e instalación no están incluidos por defecto. Se cotizan aparte.
- La solicitud no constituye reserva confirmada hasta que Sonido Líder verifique disponibilidad y acepte el pedido.

## Requisitos

- Python 3.11 o superior (probado con 3.12).
- PostgreSQL 14 o superior (probado con PostgreSQL 17).
- pgAdmin 4, opcional, para administrar visualmente la base.
- Cliente `pg_dump` (PostgreSQL Client Tools) para crear respaldos.

## 1. Crear la base de datos en pgAdmin

1. Inicia PostgreSQL y abre pgAdmin 4.
2. Conéctate al servidor local.
3. Crea una base de datos llamada `sonido_lider`.

La aplicación crea las tablas, funciones, triggers y vistas automáticamente al iniciar por primera vez.

## 2. Configurar el proyecto

Copia `.env.example` como `.env` y completa:

```env
DATABASE_URL=postgresql://postgres:TU_PASSWORD@localhost:5432/sonido_lider
SECRET_KEY=CAMBIAR_POR_UNA_CLAVE_ALEATORIA_LARGA
PRODUCCION=0
DB_AUTO_MIGRAR=1
```

No subas `.env` ni contraseñas a GitHub (`.gitignore` ya lo excluye).

## 3. Instalar y ejecutar en Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python crear_admin.py
python app.py
```

Abrir `http://127.0.0.1:5000`.

Para probar desde otros equipos de la red local (LAN), agrega `HOST=0.0.0.0` al `.env`, abre `http://IP_DEL_SERVIDOR:5000` en el otro equipo y permite el puerto 5000 en el firewall de Windows.

## 4. Ver la base en pgAdmin

`Servers → PostgreSQL → Databases → sonido_lider → Schemas → public`

- `Tables`: 18 tablas (17 del sistema y `schema_migrations`).
- `Views`: `v_stock_items`, `v_resumen_cotizaciones`, `v_paquetes_valor`.
- `Functions`: `fn_total_cotizacion`, `fn_conceptos_pendientes` y las funciones de los triggers.
- `Procedures`: `sp_cambiar_estado`.
- Triggers: en cada tabla, carpeta `Triggers`.

Haz clic derecho → Refresh después del primer inicio de la aplicación.

## 5. Archivos de base de datos

| Archivo | Contenido | Cuándo se ejecuta |
|---|---|---|
| `database/schema_postgresql.sql` | Tablas, claves, restricciones CHECK e índices | En cada arranque (idempotente) |
| `database/migraciones/NNN_*.sql` | Cambios de versión (002: de 3.1 a 3.2) | Una sola vez, en bases ya existentes |
| `database/objetos_bd.sql` | Funciones, procedimiento, triggers y vistas | En cada arranque (idempotente) |
| `database/datos_iniciales.sql` | Categorías, equipos y paquetes de ejemplo | Una vez, con el catálogo vacío |
| `database/roles_seguridad.sql` | Roles `sonido_app` y `sonido_lectura` con permisos | **Manual**, en pgAdmin, como superusuario |

Las versiones aplicadas quedan registradas en la tabla `schema_migrations`. Una base de la v3.1 se actualiza sola al iniciar la v3.2 (haz un respaldo antes).

## 6. Respaldos

`python respaldo.py` crea un archivo `.dump` en `data/respaldos` mediante `pg_dump` y conserva los 14 más recientes.

Restauración de ejemplo:
```bash
pg_restore --clean --if-exists --no-owner --dbname="postgresql://usuario:clave@host:5432/sonido_lider" archivo.dump
```

## 7. Despliegue

El proyecto no está ligado a un proveedor. El servicio debe soportar Python/Flask y permitir configurar `DATABASE_URL` hacia una instancia PostgreSQL accesible.

Configura `DATABASE_URL`, `SECRET_KEY` y `PRODUCCION=1`. Comando WSGI habitual:
```bash
gunicorn app:app
```

En producción se recomienda conectar la aplicación con el rol limitado `sonido_app` (ver `database/roles_seguridad.sql`) y poner `DB_AUTO_MIGRAR=0`. Las migraciones se ejecutan entonces con el usuario dueño de la base.

## 8. Documentación adicional

- `docs/CAMBIOS_V3.2.md`: cambios de esta versión.
- `docs/DOCUMENTACION_TECNICA_POSTGRESQL.md`: arquitectura, esquema, objetos de base de datos y seguridad.
- `docs/MATRIZ_ESTADO_FUNCIONALIDADES_V3.md`: funcionalidades implementadas y pendientes.
- `docs/ACTUALIZACION_PANEL_Y_GALERIA.md`: galería, categorías y buscador.
- `docs/00_Antecedentes/`: documentos originales.

## Pendiente funcional

Calendario de reservas (control de stock por fecha), gestión completa de eventos, personal técnico, finanzas y reportes PDF/Excel.
