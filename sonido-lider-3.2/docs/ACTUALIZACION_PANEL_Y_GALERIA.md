# Actualización de panel administrativo y galería

## Galería
- Se reemplaza la composición de tarjetas fijas por un carrusel horizontal continuo.
- Se duplica visualmente la secuencia para un desplazamiento cíclico sin flechas.
- El visitante puede pausar al pasar el puntero y arrastrar con mouse o deslizar con el dedo.
- Las tarjetas mantienen inclinación 3D suave según la posición del puntero.
- El clic abre el visor de imagen grande, con navegación por teclado y gesto horizontal.
- La galería solicita la imagen original (`/media/<id>`) en lugar de la miniatura (`?m=1`).
- Las nuevas imágenes se guardan hasta 2560 px y WebP calidad 90; la miniatura se genera hasta 1600 px y calidad 86. Las imágenes ya almacenadas no se reprocesan automáticamente.

## Administración de categorías
- Se añade `/admin/categorias`.
- Permite crear y renombrar categorías.
- Muestra el número de equipos asociados.
- Permite eliminar únicamente categorías sin equipos asociados.
- La creación, edición y eliminación están restringidas al rol admin.
- El menú lateral incorpora el acceso Categorías.
- La pantalla de equipos enlaza al módulo independiente de categorías.

## Buscador administrativo
- Se añade `/admin/buscar?q=...`.
- El buscador global aparece en el panel lateral superior (formulario en el encabezado del área principal).
- Busca equipos, categorías, paquetes, clientes y cotizaciones; los usuarios se incluyen para el rol admin.
- Utiliza consultas parametrizadas y `ILIKE` de PostgreSQL.
- Los resultados enlazan al módulo correspondiente.

## Consideraciones
- Las fotos existentes se muestran desde el original almacenado, si la fila `imagenes.datos` contiene la versión grande.
- Para mejorar también la calidad de fotos ya subidas, se deben volver a cargar los originales desde el panel de galería.
- Se deben probar permisos, eliminación protegida por relaciones, búsqueda y gestos en dispositivos móviles.
