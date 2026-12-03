"""Procesa las fotos subidas: valida, corrige rotación y las comprime a WebP."""
import io

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PIXELES = 50_000_000  # protege contra imágenes "bomba"
Image.MAX_IMAGE_PIXELS = MAX_PIXELES


class ImagenInvalida(ValueError):
    pass


def _webp(img, lado_max, calidad):
    copia = img.copy()
    copia.thumbnail((lado_max, lado_max), Image.LANCZOS)
    buf = io.BytesIO()
    copia.save(buf, "WEBP", quality=calidad, method=6)
    return buf.getvalue(), copia.size


def procesar(contenido: bytes):
    """Devuelve (grande, miniatura, ancho, alto). Acepta solo JPEG, PNG y WebP reales."""
    try:
        img = Image.open(io.BytesIO(contenido))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ImagenInvalida("Usa una foto JPG, PNG o WebP.")
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ImagenInvalida("El archivo no es una imagen válida.")
    grande, (ancho, alto) = _webp(img, 2560, 90)
    mini, _ = _webp(img, 1600, 86)
    return grande, mini, ancho, alto
