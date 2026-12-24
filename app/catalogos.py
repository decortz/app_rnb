"""Catálogos (datos estáticos) y clientes con sus sedes."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import db
from .exportar import exportar
from .models import (ESTADOS_REENCAUCHE, CatalogoFVU, CatalogoLlantas, CatalogoMateriales,
                     CatalogoReencauche, Cliente)
from .permisos import puede, requiere

bp = Blueprint("catalogos", __name__, url_prefix="/catalogos")

# clave: (título, modelo, {campo: (etiqueta, tipo, obligatorio)}, permiso)
CATALOGOS = {
    "llantas": ("Catálogo de llantas (carcasas)", CatalogoLlantas,
                {"marca": ("Marca de la carcasa", "texto", True),
                 "diseno": ("Diseño (labrado original)", "texto", False),
                 "dimension": ("Dimensión (ancho / alto, ej. 295/80)", "texto", False),
                 "rin": ("Rin", "texto", False)}, "catalogos_inventario"),
    "reencauche": ("Catálogo de reencauche (bandas y productos)", CatalogoReencauche,
                   {"estado": ("Estado (la app solo ofrece las confirmadas)", "estado", True),
                    "codigo_producto": ("Código de producto terminado", "texto", False),
                    "producto_diseno": ("Diseño del producto", "texto", False),
                    "marca": ("Marca", "texto", False),
                    "dimension": ("Dimensión (ej. 295/80R22.5)", "texto", False),
                    "rin": ("Rin", "texto", False),
                    "tamano": ("Tamaño de la receta (grande / pequeña)", "texto", False),
                    "codigo_banda": ("Código de banda (materia prima)", "texto", False),
                    "banda_diseno": ("Banda del proveedor", "texto", False),
                    "ancho_banda": ("Ancho de banda (mm)", "numero", False),
                    "peso_banda_kg": ("Peso de la banda (kg)", "numero", False),
                    "valor_kg": ("Valor por kilo", "numero", False),
                    "cojin_riven_kg": ("Cojín / Riven (kg)", "numero", False),
                    "cordon_ralen_kg": ("Cordón / Ralen (kg)", "numero", False),
                    "orbic_rimen_kg": ("Orbic / Rimen (kg)", "numero", False),
                    "cemento_renit_kg": ("Cemento / Renit (kg)", "numero", False),
                    "observacion": ("Observación", "texto", False)}, "catalogos_inventario"),
    "fvu": ("Catálogo FVU (códigos de rechazo)", CatalogoFVU,
            {"codigo": ("Código", "texto", True),
             "descripcion": ("Descripción", "texto", True),
             "categoria": ("Categoría", "texto", False)}, "catalogos"),
    "materiales": ("Catálogo de materiales (materias primas, parches, proveedores)",
                   CatalogoMateriales,
                   {"materia_prima": ("Materia prima (Caucho, Goma, Cemento, Disolvente, Parche...)",
                                      "texto", True),
                    "referencia": ("Referencia (para parches: 8, 20, 22...)", "texto", False),
                    "proveedor": ("Proveedor", "texto", False),
                    "marca": ("Marca", "texto", False),
                    "costo": ("Costo", "numero", False),
                    "lote": ("Lote", "texto", False)}, "catalogos_inventario"),
}


def validar_combinacion(datos):
    """Una combinación confirmada necesita lo que usan la D2 y la ficha para ofrecerla."""
    if not datos.get("codigo_producto") and not datos.get("codigo_banda"):
        return ["escriba el código del producto, el de la banda o los dos."]
    if datos.get("estado") != "confirmada":
        return []
    faltan = [c for c in ("codigo_producto", "producto_diseno", "dimension", "rin", "codigo_banda")
              if not datos.get(c)]
    return [f"una combinación confirmada necesita {', '.join(faltan)}."] if faltan else []


def _config(clave):
    if clave not in CATALOGOS:
        abort(404)
    config = CATALOGOS[clave]
    if not puede(config[3]):
        abort(403)
    return config


def _pk(obj):
    return obj.codigo if isinstance(obj, CatalogoFVU) else obj.id


def _error_bd(e):
    detalle = str(getattr(e, "orig", e)).splitlines()[0][:250]
    if "unique" in detalle.lower() or "duplicate" in detalle.lower():
        return "Ya existe un registro con ese código, NIT o combinación de producto y banda."
    return f"La base de datos rechazó el registro: {detalle}"


@bp.route("/")
@login_required
def indice():
    visibles = {k: v[0] for k, v in CATALOGOS.items() if puede(v[3])}
    if not visibles and not puede("catalogos"):
        abort(403)
    return render_template("catalogos/indice.html", catalogos=visibles)


@bp.route("/<clave>")
@login_required
def lista(clave):
    if clave == "clientes":
        return redirect(url_for("catalogos.clientes"))
    titulo, modelo, campos, _ = _config(clave)
    orden = modelo.codigo if modelo is CatalogoFVU else modelo.id
    registros = modelo.query.order_by(orden).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        filas = [{campos[c][0] if c != "id" else "id": getattr(r, c) for c in
                  (["id"] if modelo is not CatalogoFVU else []) + list(campos)} for r in registros]
        return exportar(filas, f"catalogo_{clave}", formato)
    return render_template("catalogos/lista.html", clave=clave, titulo=titulo, campos=campos,
                           registros=registros, pk=_pk)


@bp.route("/<clave>/nuevo", methods=["GET", "POST"])
@bp.route("/<clave>/editar/<rid>", methods=["GET", "POST"])
@login_required
def form(clave, rid=None):
    titulo, modelo, campos, _ = _config(clave)
    if rid is not None:
        obj = db.session.get(modelo, rid if modelo is CatalogoFVU else int(rid))
        if obj is None:
            abort(404)
    else:
        obj = modelo()
    if request.method == "POST":
        errores = []
        for campo, (etiqueta, tipo, oblig) in campos.items():
            v = request.form.get(campo, "").strip()
            if campo == "codigo":
                v = v.upper()
            if oblig and not v:
                errores.append(f"{etiqueta} es obligatorio.")
                continue
            if tipo == "numero" and v:
                try:
                    v = Decimal(v.replace(".", "").replace(",", ".")) if "," in v else Decimal(v)
                except InvalidOperation:
                    errores.append(f"{etiqueta} debe ser un número.")
                    continue
            if campo == "codigo" and rid is not None and v != obj.codigo:
                errores.append("El código no se puede cambiar; borre el registro y créelo de nuevo.")
                continue
            if tipo == "estado" and v not in ESTADOS_REENCAUCHE:
                errores.append("Elija el estado.")
                continue
            vacio = None if modelo.__table__.c[campo].nullable else ""
            setattr(obj, campo, v if v != "" else vacio)
        if clave == "reencauche" and not errores:
            errores = [e[0].upper() + e[1:] for e in
                       validar_combinacion({c: getattr(obj, c) for c in campos})]
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            try:
                if rid is None:
                    db.session.add(obj)
                db.session.commit()
                flash("Registro guardado.", "ok")
                return redirect(url_for("catalogos.lista", clave=clave))
            except (IntegrityError, SQLAlchemyError) as e:
                db.session.rollback()
                flash(_error_bd(e), "error")
    return render_template("catalogos/form.html", clave=clave, titulo=titulo, campos=campos,
                           obj=obj, nuevo=rid is None, estados=ESTADOS_REENCAUCHE)


@bp.route("/<clave>/borrar/<rid>", methods=["POST"])
@login_required
def borrar(clave, rid):
    _titulo, modelo, _campos, _ = _config(clave)
    obj = db.session.get(modelo, rid if modelo is CatalogoFVU else int(rid))
    if obj is None:
        abort(404)
    db.session.delete(obj)
    db.session.commit()
    flash("Registro borrado. Los documentos que ya lo usaron conservan su copia del dato.", "ok")
    return redirect(url_for("catalogos.lista", clave=clave))


# ---------------------------------------------------------------- clientes

@bp.route("/clientes")
@login_required
@requiere("catalogos")
def clientes():
    registros = Cliente.query.order_by(Cliente.nombre).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        filas = [{"id": c.id, "NIT": c.nit, "Nombre": c.nombre, "Dirección": c.direccion,
                  "Ciudad": c.ciudad, "Correo": c.correo_contacto,
                  "Teléfono": c.telefono_contacto, "Cantidad de sedes": c.cantidad_sedes,
                  "Sedes": " | ".join(f"{s.get('nombre', '')} - {s.get('direccion', '')} - "
                                      f"{s.get('ciudad', '')}" for s in (c.sedes or [])),
                  "Activo": "Sí" if c.activo else "No"} for c in registros]
        return exportar(filas, "clientes", formato)
    return render_template("catalogos/clientes.html", clientes=registros)


@bp.route("/clientes/nuevo", methods=["GET", "POST"])
@bp.route("/clientes/<int:cid>", methods=["GET", "POST"])
@login_required
@requiere("catalogos")
def cliente_form(cid=None):
    c = db.get_or_404(Cliente, cid) if cid else Cliente(sedes=[])
    if request.method == "POST":
        f = request.form
        errores = []
        datos = {k: f.get(k, "").strip() for k in
                 ("nit", "nombre", "direccion", "ciudad", "correo_contacto", "telefono_contacto")}
        if not datos["nit"] or not datos["nombre"]:
            errores.append("NIT y nombre son obligatorios.")
        sedes = []
        nombres = f.getlist("sede_nombre[]")
        for i, nombre in enumerate(nombres):
            nombre = nombre.strip()
            direccion = (f.getlist("sede_direccion[]") + [""] * len(nombres))[i].strip()
            ciudad = (f.getlist("sede_ciudad[]") + [""] * len(nombres))[i].strip()
            if not nombre:
                errores.append(f"Sede {i + 1}: escriba el nombre.")
            sedes.append({"nombre": nombre, "direccion": direccion, "ciudad": ciudad})
        if not sedes:
            errores.append("El cliente debe tener al menos una sede.")
        if len({s["nombre"].upper() for s in sedes}) != len(sedes):
            errores.append("Hay sedes con el mismo nombre.")
        if errores:
            for e in errores:
                flash(e, "error")
            c.sedes = sedes
            for k, v in datos.items():
                setattr(c, k, v)
        else:
            for k, v in datos.items():
                setattr(c, k, v or None)
            c.sedes = sedes
            c.cantidad_sedes = len(sedes)
            c.activo = "activo" in f
            try:
                if not cid:
                    db.session.add(c)
                db.session.commit()
                flash("Cliente guardado.", "ok")
                return redirect(url_for("catalogos.clientes"))
            except SQLAlchemyError as e:
                db.session.rollback()
                flash(_error_bd(e), "error")
    return render_template("catalogos/cliente_form.html", c=c)
