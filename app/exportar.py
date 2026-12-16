"""Descarga de cualquier lista en CSV o Excel."""
import csv
import io

from flask import Response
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
