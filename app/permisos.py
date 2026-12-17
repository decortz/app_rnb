"""Qué puede hacer cada rol. El administrador puede todo."""
from functools import wraps

from flask import abort
from flask_login import current_user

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
