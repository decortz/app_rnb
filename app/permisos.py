"""Qué puede hacer cada rol. El administrador puede todo."""
from functools import wraps

from flask import abort
from flask_login import current_user

from .models import ROLES_PLANTA, D2OrdenProduccion

PERMISOS = {
    "usuarios": {"admin"},
    "catalogos": {"admin"},
    "catalogos_inventario": {"admin", "compras_inventarios"},  # catalogo_materiales
    "catalogos_carga": {"admin", "compras_inventarios"},  # subir catálogos por CSV
    "clientes_carga": {"admin"},  # subir clientes por CSV
    "d1_crear": {"admin", "rtc", "cliente", "coordinador_logistico"},
    "d1_ver": {"admin", "rtc", "cliente", "coordinador_logistico", "operador_logistico"},
    "d2_crear": {"admin", "operador_logistico", "coordinador_logistico"},
    "d2_editar": {"admin", "coordinador_logistico"},
    "d1_planta": {"admin", "coordinador_logistico"},  # asignar o corregir la planta de una D1
    "d2_movimientos": {"admin", "operador_logistico", "coordinador_logistico"},
    "d3_crear": {"admin", "supervisor_planta"},
    "d3_editar": {"admin", "supervisor_planta"},
    "d3_ver": {"admin", "supervisor_planta", "coordinador_logistico", "operador_logistico",
               "auxiliar_administrativo", "compras_inventarios", "rtc"},
    "d4_crear": {"admin", "auxiliar_administrativo"},
    "d5_crear": {"admin", "auxiliar_administrativo"},
    "d6_crear": {"admin", "coordinador_logistico"},
    "d6_entregar": {"admin", "coordinador_logistico", "operador_logistico"},
    "d456_ver": {"admin", "auxiliar_administrativo", "coordinador_logistico",
                 "operador_logistico", "compras_inventarios", "rtc"},
    "d2_ver": {"admin", "operador_logistico", "coordinador_logistico", "cliente",
               "supervisor_planta", "auxiliar_administrativo", "compras_inventarios", "rtc"},
}


def puede(accion):
    if not current_user.is_authenticated:
        return False
    if current_user.rol == "admin":
        return True
    return current_user.rol in PERMISOS.get(accion, set())


def requiere(accion):
    def deco(f):
        @wraps(f)
        def envoltura(*args, **kwargs):
            if not puede(accion):
                abort(403)
            return f(*args, **kwargs)
        return envoltura
    return deco


# ---------------------------------------------------------------- documentos por planta

def limitado_a_planta():
    """El usuario trabaja en una sola planta y solo ve los documentos de ella."""
    return current_user.is_authenticated and current_user.rol in ROLES_PLANTA


def filtrar_planta(q, modelo):
    """Limita una consulta a la planta del usuario. Sin planta asignada no ve ningún documento.
    D1 y D2 guardan la planta; D3 a D6 la toman de su orden de producción."""
    if not limitado_a_planta():
        return q
    planta = current_user.planta or ""
    if hasattr(modelo, "planta"):
        return q.filter(modelo.planta == planta)
    ordenes = D2OrdenProduccion.query.with_entities(D2OrdenProduccion.numero_op) \
        .filter(D2OrdenProduccion.planta == planta)
    return q.filter(modelo.numero_op.in_(ordenes))


def verificar_planta(doc):
    """Error 403 si el documento (D1 a D6) es de otra planta."""
    modelo = type(doc)
    if limitado_a_planta() and not filtrar_planta(modelo.query.filter(modelo.id == doc.id),
                                                  modelo).count():
        abort(403)
