"""Estado de llantas: buscador con línea de tiempo.

Cualquier usuario puede consultarlo; un cliente solo ve sus llantas, y los usuarios asignados a
una planta, las de esa planta.
Las etapas salen del estado de la llanta en la D2 y de los documentos que la incluyen
(D3 ficha, D4 factura, D5 documento de rechazo, D6 remisión).
"""
from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from . import db
from .models import (RECHAZO_OBVIO, D2OrdenProduccion, D3FichaTrabajo, D4Factura,
                     D5DocumentoRechazo, D6Remision)
from .permisos import filtrar_planta

bp = Blueprint("estado", __name__, url_prefix="/estado")

LIMITE = 50  # llantas por búsqueda

# Etapas de la línea de tiempo, en orden
ETAPAS = ["En recolección", "Ingresó a planta", "Ingresó a producción",
          "Finalizada o rechazada", "Facturada", "En camino a tu vehículo"]


def _numero(texto, prefijo):
    """'OP-00012', 'op12' o '12' -> 12."""
    t = (texto or "").strip().upper().replace(prefijo, "").replace("-", "").strip().lstrip("0")
    return int(t) if t.isdigit() else None


def _fecha(v, hora=True):
    if not v:
        return ""
    return v.strftime("%Y-%m-%d %H:%M") if hora and hasattr(v, "hour") else v.strftime("%Y-%m-%d")


def _docs_por_llanta(modelo, numeros):
    """{d2_id: documento} de los documentos de esas órdenes que incluyen cada llanta."""
    mapa = {}
    if numeros:
        for doc in modelo.query.filter(modelo.numero_op.in_(numeros)):
            for ll in doc.llantas or []:
                mapa[ll.get("d2_id")] = doc
    return mapa


def linea_de_tiempo(ll, d4, d5, d6):
    """Etapas de una llanta: [{nombre, detalle, fecha, hecho, actual}] y el texto del estado."""
    ficha = ll.d3
    rechazada = ll.estado == "Rechazada" or (ficha is not None and ficha.resultado == "Rechazada")
    etapas = [
        {"nombre": ETAPAS[0], "fecha": _fecha(ll.fecha), "detalle": ll.consecutivo},
        {"nombre": ETAPAS[1], "fecha": _fecha(ll.fecha_ingreso_planta, hora=False),
         "detalle": ll.planta},
        {"nombre": ETAPAS[2], "fecha": _fecha(ll.fecha_ingreso_produccion), "detalle": ""},
        {"nombre": "Rechazada" if rechazada else ("Finalizada" if ficha else ETAPAS[3]),
         "fecha": _fecha(ficha.fecha_finalizacion) if ficha else "",
         "detalle": ("Código " + (ficha.codigo_fvu or "") if rechazada else "Por facturar")
         if ficha else ""},
        {"nombre": "Documento de rechazo" if rechazada else ETAPAS[4],
         "fecha": _fecha(d5.fecha if rechazada and d5 else (d4.fecha_factura if d4 else None)),
         "detalle": ((d5.consecutivo if d5 else "") if rechazada else
                     (f"Factura {d4.numero_factura}" if d4 else "")) + " · En proceso de entrega"
         if (d5 if rechazada else d4) else ""},
        {"nombre": "Entregada" if d6 and d6.fecha_entrega else ETAPAS[5],
         "fecha": _fecha(d6.fecha_entrega or d6.fecha) if d6 else "",
         "detalle": d6.consecutivo if d6 else ""},
    ]
    # Etapa actual según el avance
    if d6:
        actual = 5
    elif (rechazada and d5) or d4:
        actual = 4
    elif ficha or ll.estado in ("Finalizada", "Rechazada"):
        actual = 3
    elif ll.fecha_ingreso_produccion or ll.estado == "Ingresó a producción":
        actual = 2
    elif ll.fecha_ingreso_planta or ll.estado == "Ingresó a planta":
        actual = 1
    else:
        actual = 0
    entregada = bool(d6 and d6.fecha_entrega)
    for i, e in enumerate(etapas):
        e["hecho"] = i <= actual
        e["actual"] = i == actual
    if entregada:
        texto = f"Entregada el {_fecha(d6.fecha_entrega, hora=False)}"
    else:
        texto = etapas[actual]["nombre"]
    return etapas, actual, texto, entregada


@bp.route("/")
@login_required
def buscar():
    f = request.args
    filtros = {k: f.get(k, "").strip() for k in ("op", "or", "serie", "serial")}
    activa = any(filtros.values())
    resultados, errores = [], []
    if activa:
        q = filtrar_planta(D2OrdenProduccion.query, D2OrdenProduccion)
        if current_user.rol == "cliente":  # un cliente solo ve sus llantas
            q = q.filter(D2OrdenProduccion.cliente_id == (current_user.cliente_id or -1))
        if filtros["op"]:
            n = _numero(filtros["op"], "OP")
            if n is None:
                errores.append("La orden de producción debe ser un número, por ejemplo 12 u OP-00012.")
            q = q.filter(D2OrdenProduccion.numero_op == (n or -1))
        if filtros["or"]:
            n = _numero(filtros["or"], "OR")
            if n is None:
                errores.append("La orden de reencauche debe ser un número, por ejemplo 7 u OR-00007.")
            q = q.filter(D2OrdenProduccion.d1_id == (n or -1))
        if filtros["serie"]:
            q = q.filter(D2OrdenProduccion.serie.ilike(f"%{filtros['serie'].upper()}%"))
        if filtros["serial"]:
            con_serial = D3FichaTrabajo.query.with_entities(D3FichaTrabajo.d2_id) \
                .filter(D3FichaTrabajo.serial.ilike(f"%{filtros['serial'].upper()}%"))
            q = q.filter(D2OrdenProduccion.id.in_(con_serial))
        llantas = [] if errores else q.order_by(D2OrdenProduccion.numero_op.desc(),
                                                D2OrdenProduccion.id).limit(LIMITE).all()
        numeros = {ll.numero_op for ll in llantas}
        d4s = _docs_por_llanta(D4Factura, numeros)
        d5s = _docs_por_llanta(D5DocumentoRechazo, numeros)
        d6s = _docs_por_llanta(D6Remision, numeros)
        for ll in llantas:
            if ll.estado == RECHAZO_OBVIO:
                resultados.append({"ll": ll, "obvio": True})
                continue
            etapas, actual, texto, entregada = linea_de_tiempo(
                ll, d4s.get(ll.id), d5s.get(ll.id), d6s.get(ll.id))
            resultados.append({"ll": ll, "obvio": False, "etapas": etapas, "actual": actual,
                               "texto": texto, "entregada": entregada})
    return render_template("estado/buscar.html", filtros=filtros, activa=activa,
                           resultados=resultados, errores=errores, limite=LIMITE,
                           total_etapas=len(ETAPAS))
