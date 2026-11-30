# Sonido Líder V3 – PostgreSQL Edition

Plataforma Flask con tres interfaces: página principal (`/`), tienda (`/tienda`) y panel privado (`/admin`). La versión de esta carpeta utiliza **PostgreSQL** como base de datos y puede administrarse visualmente desde **pgAdmin 4**.

## Funcionalidad comercial

- La tienda muestra precios exactos de equipos y paquetes.
- El cliente configura su pedido, indica fecha, horario y ubicación, y genera una proforma PDF.
- La solicitud se continúa por WhatsApp. La tienda no procesa pagos.
- El enlace normal de WhatsApp no adjunta el PDF automáticamente: el cliente debe descargarlo y adjuntarlo al chat.
- Transporte, traslado, montaje, desmontaje e instalación no están incluidos por defecto. Se cotizan aparte.
- La solicitud no constituye reserva confirmada hasta que Sonido Líder verifique disponibilidad y acepte el pedido.

## Requisitos

- Python 3.10 o superior (según compatibilidad de dependencias).
- PostgreSQL 14 o superior recomendado.
- pgAdmin 4 opcional para administrar visualmente la base.
- Cliente `pg_dump` para crear respaldos.

## 1. Crear base de datos en pgAdmin

1. Inicia PostgreSQL y abre pgAdmin 4.
2. Conéctate al servidor local.
3. Crea una base de datos llamada `sonido_lider`.
4. Usa el usuario y contraseña de PostgreSQL que configuraste.

La aplicación crea las tablas automáticamente al iniciar por primera vez usando `database/schema_postgresql.sql`.

## 2. Configurar el proyecto

Copia `.env.example` como `.env` y configura:

```env
DATABASE_URL=postgresql://postgres:TU_PASSWORD@localhost:5432/sonido_lider
SECRET_KEY=CAMBIAR_POR_UNA_CLAVE_ALEATORIA_LARGA
PRODUCCION=0
```

No subas `.env` ni contraseñas a GitHub.

## 3. Instalar y ejecutar en Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python crear_admin.py
python app.py
```

Abrir `http://127.0.0.1:5000`.

## 4. Ver las tablas en pgAdmin

En pgAdmin:
`Servers → PostgreSQL → Databases → sonido_lider → Schemas → public → Tables`

Haz clic derecho en Tables → Refresh después del primer inicio de la aplicación.

## 5. Esquema y migraciones

- `database/schema_postgresql.sql`: esquema consolidado vigente para PostgreSQL.
- `database/schema.sql` y `database/migracion_2.sql`: se conservan como archivos históricos SQLite; no ejecutarlos en PostgreSQL.
- `database/datos_iniciales.sql`: carga inicial de categorías, equipos y paquetes; utiliza sintaxis compatible con PostgreSQL.

## 6. Respaldos

`python respaldo.py` crea un archivo PostgreSQL `.dump` mediante `pg_dump`. Se requiere tener PostgreSQL Client Tools instalado y `pg_dump` en PATH.

Restauración de ejemplo:
```bash
pg_restore --clean --if-exists --no-owner --dbname="postgresql://usuario:clave@host:5432/sonido_lider" archivo.dump
```

## 7. Despliegue portable

El proyecto no está ligado a un proveedor concreto. Para desplegarlo, el servicio debe soportar Python/Flask y permitir configurar `DATABASE_URL` para una instancia PostgreSQL accesible desde el servidor.

Configura:
- `DATABASE_URL`
- `SECRET_KEY`
- `PRODUCCION=1`
- almacenamiento persistente/externo para archivos que deban sobrevivir a reinicios, si se incorporan cargas fuera de la base de datos.

Comando WSGI/Gunicorn habitual:
```bash
gunicorn app:app
```

No todos los proveedores ofrecen PostgreSQL incluido ni red/conexión idéntica; se debe verificar conectividad, SSL, persistencia y límites del proveedor elegido.

## 8. Documentación adicional

Consulta:
- `docs/DOCUMENTACION_TECNICA_POSTGRESQL.md`
- `docs/MATRIZ_ESTADO_FUNCIONALIDADES_V3.md`
- `docs/00_Antecedentes/` para los documentos originales.

## Pendiente funcional

Calendario de reservas, gestión completa de eventos, personal técnico, finanzas, reportes PDF/Excel y edición de equipos dentro de una cotización siguen siendo etapas pendientes si no se desarrollan y prueban explícitamente.


## Actualizaciones de interfaz (noviembre 2026)

- Galería principal convertida en carrusel horizontal continuo, arrastrable con mouse y deslizable en móvil; sin flechas.
- Efecto 3D sutil sobre cada fotografía y visor ampliado al seleccionar.
- La galería usa la imagen original almacenada en lugar de la miniatura.
- Las nuevas fotografías se procesan hasta 2560 px (WebP calidad 90) y miniaturas hasta 1600 px (calidad 86). Para renovar fotos antiguas, vuelve a subir el archivo original.
- Nuevo módulo `/admin/categorias` para crear, renombrar y eliminar categorías sin equipos asociados. Solo el rol `admin` puede modificar categorías.
- Buscador general `/admin/buscar`, disponible desde el panel; busca equipos, categorías, paquetes, clientes, cotizaciones y usuarios (estos últimos solo para admin).

Consulta `docs/ACTUALIZACION_PANEL_Y_GALERIA.md`.
