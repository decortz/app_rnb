"""Descarga de cualquier lista en CSV o Excel."""
import csv
import io
from datetime import datetime

from flask import Response
from openpyxl import Workbook


def exportar(filas: list[dict], nombre: str, formato: str) -> Response:
    columnas = list(filas[0].keys()) if filas else []
    sello = datetime.now().strftime("%Y%m%d_%H%M")
    if formato == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = nombre[:30]
        ws.append(columnas)
        for f in filas:
            ws.append([f[c] for c in columnas])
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
