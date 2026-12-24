"""Buscador común de los documentos.

Las páginas no cargan documentos al abrirse: muestran primero lo pendiente y, al final, este
buscador. Solo se consulta la base cuando el usuario escribe o elige algún filtro.
"""
from datetime import date, datetime, time, timedelta

from flask import request
from sqlalchemy import Date, DateTime, func
from flask_login import current_user

from .models import Cliente, D2OrdenProduccion, D3FichaTrabajo
from .reencauche import disenos

LIMITE = 200  # máximo de resultados por búsqueda


class Busqueda:
    """Filtros del buscador leídos de la dirección (?texto=...&cliente=...&desde=...)."""

    def __init__(self):
        a = request.args
        self.texto = a.get("texto", "").strip().upper()
        self.cliente = a.get("cliente", type=int)
        self.banda = a.get("banda", "").strip()  # diseño de banda (producto terminado)
        self.desde = _dia(a.get("desde"))
        self.hasta = _dia(a.get("hasta"))
        if current_user.rol == "cliente":  # un cliente solo ve lo suyo
            self.cliente = current_user.cliente_id
        self.activa = bool(self.texto or a.get("cliente") or self.banda or self.desde or self.hasta)

    def numero(self, prefijo):
        """'OP-00012', 'op12' o '12' -> 12 (None si no es un número)."""
        t = self.texto.replace(prefijo, "").replace("-", "").strip().lstrip("0")
        return int(t) if t.isdigit() else None

    def fechas(self, q, columna):
        es_dia = isinstance(columna.type, Date) and not isinstance(columna.type, DateTime)
        if self.desde:
            q = q.filter(columna >= (self.desde if es_dia else datetime.combine(self.desde, time.min)))
        if self.hasta:
            fin = self.hasta + timedelta(days=1)
            q = q.filter(columna < (fin if es_dia else datetime.combine(fin, time.min)))
        return q

    def cliente_de(self, q, columna):
        return q.filter(columna == self.cliente) if self.cliente else q

    def ops_con_banda(self):
        """Órdenes de producción con alguna llanta del diseño elegido."""
        return llantas_con_diseno(self.banda).with_entities(D2OrdenProduccion.numero_op).distinct()


def llantas_con_diseno(diseno):
    """Llantas a las que se les aplicó el diseño o, si aún no tienen ficha, que lo solicitaron."""
    return D2OrdenProduccion.query.outerjoin(D3FichaTrabajo).filter(
        func.coalesce(D3FichaTrabajo.producto_diseno, D2OrdenProduccion.diseno_solicitado) == diseno)


def _dia(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


def opciones_buscador(con_banda=False):
    """Listas para los filtros del formulario."""
    datos = {"b": Busqueda(), "limite": LIMITE}
    if current_user.rol != "cliente":
        datos["clientes_f"] = Cliente.query.order_by(Cliente.nombre).all()
    if con_banda:
        datos["bandas_f"] = disenos()
    return datos
