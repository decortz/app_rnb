"""Guarda firmas y fotos en Supabase Storage (o en disco local si no está configurado)."""
import base64
import os
import uuid
from urllib.parse import urlsplit

import requests
from flask import current_app, url_for

def _url_base(valor: str) -> str:
    """Solo https://xxxx.supabase.co, aunque se haya pegado con /rest/v1 u otra ruta."""
    valor = valor.strip()
    p = urlsplit(valor)
    return f"{p.scheme}://{p.netloc}" if p.scheme and p.netloc else valor.rstrip("/")


SUPABASE_URL = _url_base(os.environ.get("SUPABASE_URL", ""))
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
BUCKET = os.environ.get("SUPABASE_BUCKET", "documentos")

EXTENSIONES = {"png", "jpg", "jpeg", "webp", "heic", "pdf"}


def revisar_storage() -> str:
    """Estado de la configuración de firmas y fotos, para /salud (sin mostrar la clave)."""
    if not SUPABASE_URL and not SUPABASE_KEY:
        return "sin configurar: firmas y fotos se guardan en el servidor y se pierden al redesplegar"
    problemas = []
    if not SUPABASE_URL.startswith("https://") or ".supabase.co" not in SUPABASE_URL:
        problemas.append("SUPABASE_URL debe ser la dirección del proyecto, "
                         "por ejemplo https://abcd1234.supabase.co")
    if not SUPABASE_KEY:
        problemas.append("falta SUPABASE_SERVICE_KEY")
    elif SUPABASE_KEY.startswith("sb_publishable_"):
        problemas.append("SUPABASE_SERVICE_KEY tiene la clave publishable; debe ser la "
                         "secret key (sb_secret_...) o la service_role")
    return "; ".join(problemas) or f"Supabase Storage, bucket '{BUCKET}'"


def _encabezados(content_type: str) -> dict:
    h = {"apikey": SUPABASE_KEY, "Content-Type": content_type}
    if not SUPABASE_KEY.startswith("sb_"):  # clave antigua (JWT service_role)
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    return h


def _guardar(datos: bytes, carpeta: str, ext: str, content_type: str) -> str:
    nombre = f"{carpeta}/{uuid.uuid4().hex}.{ext}"
    if SUPABASE_URL or SUPABASE_KEY:
        estado = revisar_storage()
        if not estado.startswith("Supabase Storage"):
            raise RuntimeError(f"configuración de Railway: {estado}")
        r = requests.post(f"{SUPABASE_URL}/storage/v1/object/{BUCKET}/{nombre}",
                          headers=_encabezados(content_type), data=datos, timeout=30)
        if not r.ok:
            raise RuntimeError(f"Supabase Storage respondió {r.status_code}: {r.text[:200]}")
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
