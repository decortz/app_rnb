"""Guarda firmas y fotos en Supabase Storage (o en disco local si no está configurado)."""
import base64
import os
import uuid

import requests
from flask import current_app, url_for

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
BUCKET = os.environ.get("SUPABASE_BUCKET", "documentos")

EXTENSIONES = {"png", "jpg", "jpeg", "webp", "heic", "pdf"}


def _guardar(datos: bytes, carpeta: str, ext: str, content_type: str) -> str:
    nombre = f"{carpeta}/{uuid.uuid4().hex}.{ext}"
    if SUPABASE_URL and SUPABASE_KEY:
        r = requests.post(
            f"{SUPABASE_URL}/storage/v1/object/{BUCKET}/{nombre}",
            headers={"Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": content_type},
            data=datos, timeout=30,
        )
        r.raise_for_status()
        # Bucket público de solo lectura; si se prefiere privado se cambia por URLs firmadas
        return f"{SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{nombre}"
    ruta = os.path.join(current_app.static_folder, "uploads", nombre)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(datos)
    return url_for("static", filename=f"uploads/{nombre}")


def guardar_firma(data_url: str, carpeta: str) -> str | None:
    """Recibe el dataURL PNG del canvas de firma."""
    if not data_url or not data_url.startswith("data:image/png;base64,"):
        return None
    datos = base64.b64decode(data_url.split(",", 1)[1])
    return _guardar(datos, carpeta, "png", "image/png")


def guardar_archivo(archivo, carpeta: str) -> str | None:
    if not archivo or not archivo.filename:
        return None
    ext = archivo.filename.rsplit(".", 1)[-1].lower()
    if ext not in EXTENSIONES:
        raise ValueError("Tipo de archivo no permitido")
    return _guardar(archivo.read(), carpeta, ext, archivo.mimetype or "application/octet-stream")
