"""Administración genérica de las bases de datos cerradas (catálogos)."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import db
from .exportar import exportar
from .models import (Banda, Cliente, CodigoFVU, DisenoOriginal, Distribuidor, MarcaLlanta, MateriaPrima,
                     Medida, MotivoRechazoObvio, Parche, Planta, Proveedor, PuestoTrabajo, Rin,
                     Sede)
from .permisos import puede

bp = Blueprint("catalogos", __name__, url_prefix="/catalogos")

# campo: (etiqueta, tipo, obligatorio). Tipos: texto, numero, opciones:<dict>, cliente
CATALOGOS = {
    "clientes": ("Clientes", Cliente, {"nit": ("NIT", "texto", True),
                                       "razon_social": ("Nombre / razón social", "texto", True),
                                       "direccion": ("Dirección", "texto", False),
                                       "correo_contacto": ("Correo de contacto", "texto", False),
                                       "telefono_contacto": ("Teléfono de contacto", "texto", False)}),
    "sedes": ("Sedes / patios de clientes", Sede, {"cliente_id": ("Cliente", "cliente", True),
                                                   "nombre": ("Nombre de la sede", "texto", True),
                                                   "direccion": ("Dirección", "texto", False),
                                                   "ciudad": ("Ciudad", "texto", False)}),
    "plantas": ("Plantas / ciudades", Planta, {"nombre": ("Planta", "texto", True),
                                               "ciudad": ("Ciudad", "texto", True)}),
    "distribuidores": ("Distribuidores", Distribuidor, {"nombre": ("Nombre", "texto", True)}),
    "marcas": ("Marcas de llanta (carcasa)", MarcaLlanta, {"nombre": ("Marca", "texto", True)}),
    "medidas": ("Medidas (ancho / alto)", Medida, {"nombre": ("Medida, ej. 295/80", "texto", True)}),
    "rines": ("Rines", Rin, {"nombre": ("Rin, ej. 22.5", "texto", True)}),
    "bandas": ("Bandas", Banda, {"marca": ("Marca", "texto", True),
                                 "diseno": ("Diseño", "texto", True),
                                 "referencia": ("Referencia", "texto", False),
                                 "codigo": ("Código", "texto", True),
                                 "ancho": ("Ancho (mm)", "numero", False)}),
    "disenos": ("Diseños originales de llanta", DisenoOriginal,
                {"nombre": ("Diseño", "texto", True)}),
    "fvu": ("Códigos FVU (rechazo en planta)", CodigoFVU,
            {"codigo": ("Código", "texto", True), "descripcion": ("Descripción", "texto", True)}),
    "rechazo_obvio": ("Códigos de rechazo obvio (patio)", MotivoRechazoObvio,
                      {"codigo": ("Código", "texto", True),
                       "descripcion": ("Descripción", "texto", True)}),
    "puestos": ("Puestos de trabajo (dónde se rechaza)", PuestoTrabajo,
                {"nombre": ("Puesto", "texto", True)}),
    "parches": ("Parches", Parche, {"referencia": ("Referencia", "texto", True)}),
    "proveedores": ("Proveedores", Proveedor, {"nit": ("NIT", "texto", False),
                                               "nombre": ("Nombre", "texto", True)}),
    "materias": ("Materias primas", MateriaPrima, {"nombre": ("Nombre", "texto", True),
                                                   "unidad": ("Unidad", "texto", True)}),
}
OPCIONES = {}  # campo -> {valor: etiqueta} para listas fijas
DE_INVENTARIO = {"proveedores", "materias"}


def _config(clave):
    if clave not in CATALOGOS:
        abort(404)
    permiso = "catalogos_inventario" if clave in DE_INVENTARIO else "catalogos"
    if not puede(permiso):
        abort(403)
    return CATALOGOS[clave]


def _valor(obj, campo):
    v = getattr(obj, campo)
    if campo == "cliente_id":
        return obj.cliente.razon_social if obj.cliente else ""
    if campo in OPCIONES:
        return OPCIONES[campo].get(v, v)
    return "" if v is None else v


@bp.route("/")
@login_required
def indice():
    visibles = {k: v[0] for k, v in CATALOGOS.items()
                if puede("catalogos_inventario" if k in DE_INVENTARIO else "catalogos")}
    if not visibles:
        abort(403)
    return render_template("catalogos/indice.html", catalogos=visibles)


@bp.route("/<clave>")
@login_required
def lista(clave):
    titulo, modelo, campos = _config(clave)
    registros = modelo.query.order_by(modelo.id).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        filas = [{**{"id": r.id}, **{campos[c][0]: _valor(r, c) for c in campos},
                  "Activo": "Sí" if r.activo else "No"} for r in registros]
        return exportar(filas, clave, formato)
    return render_template("catalogos/lista.html", clave=clave, titulo=titulo, campos=campos,
                           registros=registros, valor=_valor)


@bp.route("/<clave>/nuevo", methods=["GET", "POST"])
@bp.route("/<clave>/<int:rid>", methods=["GET", "POST"])
@login_required
def form(clave, rid=None):
    titulo, modelo, campos = _config(clave)
    obj = db.session.get(modelo, rid) if rid else modelo()
    if rid and obj is None:
        abort(404)
    if request.method == "POST":
        errores = []
        for campo, (etiqueta, tipo, oblig) in campos.items():
            v = request.form.get(campo, "").strip()
            if oblig and not v:
                errores.append(f"{etiqueta} es obligatorio.")
                continue
            if tipo == "numero" and v:
                try:
                    v = Decimal(v.replace(",", "."))
                except InvalidOperation:
                    errores.append(f"{etiqueta} debe ser un número.")
                    continue
            elif tipo == "cliente":
                v = int(v)
            elif tipo == "opciones" and v not in OPCIONES[campo]:
                errores.append(f"{etiqueta} no es válido.")
                continue
            setattr(obj, campo, v or None)
        obj.activo = "activo" in request.form
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            try:
                if not rid:
                    db.session.add(obj)
                db.session.commit()
                flash("Registro guardado.", "ok")
                return redirect(url_for("catalogos.lista", clave=clave))
            except IntegrityError as e:
                db.session.rollback()
                detalle = str(getattr(e, "orig", e)).splitlines()[0][:250]
                if "unique" in detalle.lower() or "duplicate" in detalle.lower():
                    flash("Ya existe un registro con ese código o nombre.", "error")
                else:
                    flash(f"La base de datos rechazó el registro: {detalle}", "error")
            except SQLAlchemyError as e:
                db.session.rollback()
                detalle = str(getattr(e, "orig", e)).splitlines()[0][:250]
                flash(f"Error de la base de datos: {detalle}", "error")
    clientes = Cliente.query.order_by(Cliente.razon_social).all() if "cliente_id" in campos else []
    return render_template("catalogos/form.html", clave=clave, titulo=titulo, campos=campos,
                           obj=obj, clientes=clientes, opciones=OPCIONES)
