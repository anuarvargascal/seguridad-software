"""Validación y guardado seguro de imágenes.

El archivo nunca se escribe con el nombre que envía el cliente:
- se valida el contenido real con Pillow (``verify``), no la extensión,
- solo se aceptan PNG, JPEG y WEBP,
- se respeta ``IMAGEN_MAX_BYTES``,
- se guarda con un nombre aleatorio en ``TARJETAS_DIR`` y permisos ``0640``.
"""
from __future__ import annotations

import io
import os
import stat
import uuid
from pathlib import Path

from flask import abort, current_app
from PIL import Image, UnidentifiedImageError

MIMES_PERMITIDOS = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def guardar_tarjeta(archivo) -> dict:
    """Valida y guarda la tarjeta profesional.

    Devuelve ``ruta``, ``nombre_original`` y ``mime``. Aborta con 400 si el
    archivo falta, está vacío, excede el límite o no es una imagen permitida.
    """
    if not archivo:
        abort(400, description="La tarjeta profesional es obligatoria.")

    contenido = archivo.read()
    archivo.seek(0)
    limite = current_app.config["IMAGEN_MAX_BYTES"]
    if not contenido:
        abort(400, description="La imagen está vacía.")
    if len(contenido) > limite:
        abort(400, description=f"La imagen excede el máximo permitido ({limite} bytes).")

    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            imagen.verify()
            formato = (imagen.format or "").lower()
    except (UnidentifiedImageError, OSError):
        abort(400, description="Archivo de imagen inválido o corrupto.")

    tipo = {"jpeg": "jpeg", "png": "png", "webp": "webp"}.get(formato)
    if tipo not in MIMES_PERMITIDOS:
        abort(400, description="Formato de imagen no permitido. Use PNG, JPEG o WEBP.")

    extension = "jpg" if tipo == "jpeg" else tipo
    nombre_generado = f"{uuid.uuid4().hex}.{extension}"
    directorio = Path(current_app.config["TARJETAS_DIR"])
    directorio.mkdir(parents=True, exist_ok=True)
    ruta = directorio / nombre_generado

    with open(ruta, "wb") as salida:
        salida.write(contenido)
    os.chmod(ruta, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP)

    return {
        "ruta": str(ruta),
        "nombre_original": archivo.filename or "tarjeta",
        "mime": MIMES_PERMITIDOS[tipo],
    }