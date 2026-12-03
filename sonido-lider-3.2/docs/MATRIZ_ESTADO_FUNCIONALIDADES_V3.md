# Matriz de funcionalidades – Sonido Líder v3.2

| Funcionalidad | Estado del proyecto base | Observación |
|---|---|---|
| Página principal | Implementada | Presentación y HERO. |
| Galería interactiva | Implementada | Parallax y gestión desde administración. |
| Tienda independiente | Implementada | Paquetes, equipos y selección. |
| Precios exactos | Implementada | Precios de equipos y paquetes. |
| Proforma PDF | Implementada | Probada en PostgreSQL 17 (v3.2). |
| WhatsApp | Implementada | Enlace preparado; adjuntar PDF manualmente. |
| Transporte e instalación | Implementada | Se cotizan por separado. |
| Panel administrativo | Implementado | Fotos, equipos, paquetes, cotizaciones, tarifas, ajustes y usuarios. |
| PostgreSQL | Implementada | Probada en PostgreSQL 17: instalación nueva y actualización desde v3.1. Producción sin certificar. |
| Objetos de BD | Implementados (v3.2) | Funciones, procedimiento `sp_cambiar_estado`, 4 triggers y 3 vistas. |
| Migraciones versionadas | Implementadas (v3.2) | `schema_migrations` + `database/migraciones/`. |
| Roles y permisos | Script incluido (v3.2) | `roles_seguridad.sql`, ejecución manual. |
| Respaldos | Implementado | `respaldo.py` con `pg_dump`; probar restauración. |
| pgAdmin | Compatible | Herramienta de administración de PostgreSQL. |
| Calendario de reservas | Pendiente | Control de conflictos por fechas. |
| Gestión de eventos | Pendiente | Módulo completo. |
| Personal técnico | Pendiente | Asignaciones y tareas. |
| Finanzas | Pendiente | Ingresos, gastos, anticipos y saldos. |
| Reportes PDF/Excel | Pendiente | Desarrollo y pruebas. |
| Migración de datos SQLite | Script manual | `migrar_sqlite_a_postgres.py`; validar con datos reales. |
