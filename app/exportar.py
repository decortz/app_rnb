"""Descarga de cualquier lista en CSV o Excel."""
import csv
import io
import zipfile

from flask import Response, request
from openpyxl import Workbook

from .models import ahora


def _celda(v):
    """openpyxl no acepta todos los tipos (p. ej. Decimal sí, listas no)."""
    if isinstance(v, (list, dict)):
        return str(v)
    return v


def exportar(filas: list[dict], nombre: str, formato: str) -> Response:
    columnas = list(filas[0].keys()) if filas else []
    sello = ahora().strftime("%Y%m%d_%H%M")
    if formato == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = nombre[:30]
        ws.append(columnas)
        for f in filas:
            ws.append([_celda(f[c]) for c in columnas])
        buf = io.BytesIO()
        wb.save(buf)
        return Response(
            buf.getvalue(),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={nombre}_{sello}.xlsx"},
        )
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")  # ";" para que Excel en español lo abra bien
    w.writerow(columnas)
    for f in filas:
        w.writerow([f[c] for c in columnas])
    return Response(
        "﻿" + buf.getvalue(),  # BOM para tildes en Excel
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={nombre}_{sello}.csv"},
    )


def _csv(filas: list[dict]) -> str:
    columnas = list(filas[0].keys()) if filas else []
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(columnas)
    for f in filas:
        w.writerow([f[c] for c in columnas])
    return "\ufeff" + buf.getvalue()


def exportar_varios(hojas: dict, nombre: str, formato: str) -> Response:
    """Varios documentos en una sola descarga: Excel con una hoja por documento, o un ZIP
    con un CSV por documento (si es uno solo, el CSV directo)."""
    sello = ahora().strftime("%Y%m%d_%H%M")
    if len(hojas) == 1:
        (titulo, filas), = hojas.items()
        return exportar(filas, titulo, formato)
    if formato == "xlsx":
        wb = Workbook()
        wb.remove(wb.active)
        for titulo, filas in hojas.items():
            ws = wb.create_sheet(titulo[:30])
            columnas = list(filas[0].keys()) if filas else ["sin resultados"]
            ws.append(columnas)
            for f in filas:
                ws.append([_celda(f[c]) for c in columnas])
        buf = io.BytesIO()
        wb.save(buf)
        return Response(
            buf.getvalue(),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={nombre}_{sello}.xlsx"},
        )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for titulo, filas in hojas.items():
            z.writestr(f"{titulo}_{sello}.csv", _csv(filas).encode("utf-8"))
    return Response(buf.getvalue(), mimetype="application/zip",
                    headers={"Content-Disposition": f"attachment; filename={nombre}_{sello}.zip"})


def _texto(v):
    """Listas guardadas dentro de una fila (llantas, parches, sedes) como texto legible."""
    if isinstance(v, list):
        return " | ".join(", ".join(f"{k}: {x}" for k, x in d.items()) if isinstance(d, dict)
                          else str(d) for d in v)
    return v


def filas_tabla(registros):
    """Todas las columnas de la tabla, con el mismo nombre que en Supabase."""
    if not registros:
        return []
    columnas = [c.name for c in registros[0].__table__.columns]
    return [{c: _texto(getattr(r, c)) for c in columnas} for r in registros]


def filas_documento(doc, lista):
    """Un documento con su lista interna (llantas, rines) como una fila por elemento:
    los datos del documento se repiten en cada fila, seguidos de los del elemento."""
    columnas = [c.name for c in doc.__table__.columns if c.name != lista]
    base = {c: _texto(getattr(doc, c)) for c in columnas}
    elementos = getattr(doc, lista) or []
    if not elementos:
        return [base]
    claves = []
    for e in elementos:
        claves += [k for k in e if k not in claves]
    return [{**base, **{f"{lista}_{k}": e.get(k) for k in claves}} for e in elementos]


def descargar_documento(filas, consecutivo):
    """Botón 'Descargar CSV' dentro de un documento abierto."""
    formato = "xlsx" if request.args.get("formato") == "xlsx" else "csv"
    return exportar(filas, consecutivo, formato)
