"""D1 Orden de reencauche y D2 Orden de producción."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import db
from .exportar import exportar
from .models import (TIPOS_SERVICIO, Banda, Cliente, CodigoRechazo, Distribuidor, LlantaOP,
                     MarcaLlanta, Medida, OrdenProduccion, OrdenReencauche, OrdenReencaucheItem,
                     Planta, RechazoObvio, Rin, Sede)
from .permisos import puede, requiere
from .storage import guardar_archivo, guardar_firma

bp = Blueprint("ordenes", __name__)


# ---------------------------------------------------------------- utilidades

def activos(modelo, orden):
    return modelo.query.filter_by(activo=True).order_by(orden).all()


def filtrar_cliente(query, modelo):
    """Un usuario cliente solo ve sus propios documentos."""
    if current_user.rol == "cliente":
        return query.filter(modelo.cliente_id == current_user.cliente_id)
    return query


def verificar_cliente(doc):
    if current_user.rol == "cliente" and doc.cliente_id != current_user.cliente_id:
        abort(403)


def filas(prefijo, campos):
    """Lee filas repetidas del formulario: prefijo_campo[] -> lista de dicts (omite vacías)."""
    columnas = {c: request.form.getlist(f"{prefijo}_{c}[]") for c in campos}
    n = max((len(v) for v in columnas.values()), default=0)
    resultado = []
    for i in range(n):
        fila = {c: (columnas[c][i].strip() if i < len(columnas[c]) else "") for c in campos}
        if any(fila.values()):
            resultado.append(fila)
    return resultado


def id_valido(modelo, valor):
    try:
        obj = db.session.get(modelo, int(valor))
    except (TypeError, ValueError):
        return None
    return obj if obj and getattr(obj, "activo", True) else None


@bp.route("/")
@login_required
def inicio():
    return render_template("inicio.html")


@bp.route("/api/sedes/<int:cliente_id>")
@login_required
def api_sedes(cliente_id):
    if current_user.rol == "cliente" and cliente_id != current_user.cliente_id:
        abort(403)
    sedes = Sede.query.filter_by(cliente_id=cliente_id, activo=True).order_by(Sede.nombre).all()
    return jsonify([{"id": s.id, "nombre": s.nombre} for s in sedes])


# ---------------------------------------------------------------- D1 Orden de reencauche

@bp.route("/ordenes-reencauche")
@login_required
@requiere("d1_ver")
def d1_lista():
    ordenes = filtrar_cliente(OrdenReencauche.query, OrdenReencauche) \
        .order_by(OrdenReencauche.id.desc()).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        datos = []
        for o in ordenes:
            for it in o.items:
                datos.append({
                    "Consecutivo": o.consecutivo, "Fecha": o.fecha.strftime("%Y-%m-%d %H:%M"),
                    "Creada por": o.creado_por.nombre, "NIT": o.cliente.nit,
                    "Cliente": o.cliente.razon_social, "Sede": o.sede.nombre if o.sede else "",
                    "Rin": it.rin.nombre, "Cantidad": it.cantidad,
                    "Total orden": o.cantidad_total, "Observaciones": o.observaciones or "",
                })
        return exportar(datos, "ordenes_reencauche", formato)
    return render_template("d1/lista.html", ordenes=ordenes)


@bp.route("/ordenes-reencauche/nueva", methods=["GET", "POST"])
@login_required
@requiere("d1_crear")
def d1_nueva():
    es_cliente = current_user.rol == "cliente"
    if request.method == "POST":
        errores = []
        cliente = current_user.cliente if es_cliente else id_valido(Cliente, request.form.get("cliente_id"))
        if not cliente:
            errores.append("Seleccione el cliente.")
        sede = None
        if request.form.get("sede_id"):
            sede = id_valido(Sede, request.form["sede_id"])
            if not sede or not cliente or sede.cliente_id != cliente.id:
                errores.append("La sede no corresponde al cliente.")
        items = []
        for i, f in enumerate(filas("item", ["rin_id", "cantidad"]), 1):
            rin = id_valido(Rin, f["rin_id"])
            try:
                cant = int(f["cantidad"])
            except ValueError:
                cant = 0
            if not rin or cant <= 0:
                errores.append(f"Línea {i}: elija el rin y una cantidad mayor a 0.")
            else:
                items.append(OrdenReencaucheItem(rin=rin, cantidad=cant))
        if not items:
            errores.append("Agregue al menos una línea de rin y cantidad.")
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            o = OrdenReencauche(creado_por=current_user, cliente=cliente, sede=sede,
                                observaciones=request.form.get("observaciones", "").strip(),
                                items=items)
            db.session.add(o)
            db.session.commit()
            flash(f"Orden de reencauche {o.consecutivo} creada.", "ok")
            return redirect(url_for("ordenes.d1_detalle", oid=o.id))
    clientes = [] if es_cliente else activos(Cliente, Cliente.razon_social)
    return render_template("d1/form.html", clientes=clientes, rines=activos(Rin, Rin.nombre))


@bp.route("/ordenes-reencauche/<int:oid>")
@login_required
@requiere("d1_ver")
def d1_detalle(oid):
    o = db.get_or_404(OrdenReencauche, oid)
    verificar_cliente(o)
    return render_template("d1/detalle.html", o=o)


# ---------------------------------------------------------------- D2 Orden de producción

def _catalogos_d2():
    return dict(
        plantas=activos(Planta, Planta.nombre),
        distribuidores=activos(Distribuidor, Distribuidor.nombre),
        marcas=activos(MarcaLlanta, MarcaLlanta.nombre),
        medidas=activos(Medida, Medida.nombre),
        rines=activos(Rin, Rin.nombre),
        bandas=activos(Banda, Banda.marca),
        codigos=CodigoRechazo.query.filter(CodigoRechazo.activo.is_(True),
                                           CodigoRechazo.uso.in_(["patio", "ambos"]))
        .order_by(CodigoRechazo.codigo).all(),
        tipos=TIPOS_SERVICIO,
    )


def _guardar_d2(op, nueva):
    """Valida el formulario y llena la orden. Devuelve lista de errores."""
    f = request.form
    errores = []
    sede = id_valido(Sede, f.get("sede_id"))
    if not sede or sede.cliente_id != op.cliente_id:
        errores.append("Seleccione la sede / patio del cliente.")
    planta = id_valido(Planta, f.get("planta_id"))
    if not planta:
        errores.append("Seleccione la planta / ciudad.")
    distribuidor = id_valido(Distribuidor, f.get("distribuidor_id")) if f.get("distribuidor_id") else None

    llantas, series = [], set()
    for i, r in enumerate(filas("ll", ["tipo", "serie", "marca", "medida", "rin", "banda"]), 1):
        refs = dict(marca=id_valido(MarcaLlanta, r["marca"]), medida=id_valido(Medida, r["medida"]),
                    rin=id_valido(Rin, r["rin"]), banda=id_valido(Banda, r["banda"]))
        if r["tipo"] not in TIPOS_SERVICIO or not r["serie"] or not all(refs.values()):
            errores.append(f"Llanta {i}: complete servicio, serie, marca, medida, rin y banda.")
            continue
        if r["serie"].upper() in series:
            errores.append(f"Llanta {i}: la serie {r['serie']} está repetida.")
            continue
        series.add(r["serie"].upper())
        llantas.append(dict(tipo_servicio=r["tipo"], serie=r["serie"].upper(), **refs))

    rechazos = []
    for i, r in enumerate(filas("rz", ["serie", "codigo", "obs"]), 1):
        codigo = id_valido(CodigoRechazo, r["codigo"])
        if not codigo:
            errores.append(f"Rechazo {i}: elija el código de rechazo.")
            continue
        rechazos.append(RechazoObvio(serie=r["serie"].upper() or None, codigo=codigo,
                                     observacion=r["obs"] or None))

    if not llantas and not rechazos:
        errores.append("Registre al menos una llanta recibida o un rechazo.")

    firma_nombre = f.get("firma_nombre", "").strip()
    firma_data = f.get("firma_data", "")
    foto = request.files.get("foto")
    tiene_firma = bool(firma_nombre and firma_data) or bool(op.firma_url and firma_nombre)
    tiene_foto = bool(foto and foto.filename) or bool(op.foto_url)
    if nueva and not (tiene_firma or tiene_foto):
        errores.append("Falta la firma del cliente (nombre y firma) o la foto de la hoja firmada.")
    if firma_data and not firma_nombre:
        errores.append("Escriba el nombre del responsable del cliente que firma.")

    if errores:
        return errores

    try:
        carpeta = f"ordenes_produccion/{op.orden_reencauche_id}"
        if firma_data:
            op.firma_url = guardar_firma(firma_data, carpeta)
        if foto and foto.filename:
            op.foto_url = guardar_archivo(foto, carpeta)
    except Exception as e:  # noqa: BLE001
        return [f"No se pudo guardar la firma o la foto: {e}"]

    op.sede, op.planta, op.distribuidor = sede, planta, distribuidor
    op.observaciones = f.get("observaciones", "").strip()
    op.firma_nombre = firma_nombre or None

    # Actualiza llantas conservando las existentes (por serie) para no perder su historial
    existentes = {ll.serie: ll for ll in op.llantas}
    nuevas = []
    for d in llantas:
        ll = existentes.get(d["serie"]) or LlantaOP()
        for k, v in d.items():
            setattr(ll, k, v)
        nuevas.append(ll)
    op.llantas = nuevas
    op.rechazos = rechazos
    return []


def _valores_form(op):
    """Valores a mostrar en el formulario: lo enviado (si hubo error) o lo guardado."""
    f = request.form
    if request.method == "POST":
        cab = {k: f.get(k, "") for k in ("sede_id", "planta_id", "distribuidor_id",
                                          "observaciones", "firma_nombre")}
        ll = filas("ll", ["tipo", "serie", "marca", "medida", "rin", "banda"])
        rz = filas("rz", ["serie", "codigo", "obs"])
    else:
        cab = {"sede_id": op.sede_id or "", "planta_id": op.planta_id or "",
               "distribuidor_id": op.distribuidor_id or "",
               "observaciones": op.observaciones or "", "firma_nombre": op.firma_nombre or ""}
        ll = [dict(tipo=x.tipo_servicio, serie=x.serie, marca=x.marca_id, medida=x.medida_id,
                   rin=x.rin_id, banda=x.banda_id) for x in op.llantas]
        rz = [dict(serie=x.serie or "", codigo=x.codigo_id, obs=x.observacion or "")
              for x in op.rechazos]
    cab = {k: str(v) for k, v in cab.items()}
    ll = [{k: str(v) for k, v in r.items()} for r in ll]
    rz = [{k: str(v) for k, v in r.items()} for r in rz]
    return {"cab": cab, "filas_ll": ll, "filas_rz": rz}


@bp.route("/ordenes-produccion")
@login_required
@requiere("d2_ver")
def d2_lista():
    ordenes = filtrar_cliente(OrdenProduccion.query, OrdenProduccion) \
        .order_by(OrdenProduccion.id.desc()).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        datos = []
        for o in ordenes:
            base = {
                "Orden producción": o.consecutivo, "Fecha": o.fecha.strftime("%Y-%m-%d %H:%M"),
                "Orden reencauche": o.orden_reencauche.consecutivo, "NIT": o.cliente.nit,
                "Cliente": o.cliente.razon_social, "Sede": o.sede.nombre,
                "Planta": str(o.planta), "Distribuidor": o.distribuidor.nombre if o.distribuidor else "",
                "Operador": o.operador.nombre, "Firmado por": o.firma_nombre or "",
            }
            for ll in o.llantas:
                datos.append({**base, "Registro": "Llanta recibida", "Servicio": ll.tipo_servicio,
                              "Serie": ll.serie, "Marca carcasa": ll.marca.nombre,
                              "Medida": ll.medida.nombre, "Rin": ll.rin.nombre,
                              "Banda solicitada": str(ll.banda), "Estado": ll.estado,
                              "Código rechazo": "", "Observación": ""})
            for rz in o.rechazos:
                datos.append({**base, "Registro": "Rechazo obvio", "Servicio": "",
                              "Serie": rz.serie or "", "Marca carcasa": "", "Medida": "",
                              "Rin": "", "Banda solicitada": "", "Estado": "Rechazada en patio",
                              "Código rechazo": str(rz.codigo), "Observación": rz.observacion or ""})
        return exportar(datos, "ordenes_produccion", formato)
    return render_template("d2/lista.html", ordenes=ordenes)


@bp.route("/ordenes-produccion/nueva", methods=["GET", "POST"])
@login_required
@requiere("d2_crear")
def d2_nueva():
    or_id = request.args.get("or", type=int)
    if not or_id:
        pendientes = OrdenReencauche.query.order_by(OrdenReencauche.id.desc()).limit(200).all()
        return render_template("d2/elegir_or.html", ordenes=pendientes)
    orden_r = db.get_or_404(OrdenReencauche, or_id)
    op = OrdenProduccion(orden_reencauche_id=orden_r.id, cliente_id=orden_r.cliente_id,
                         cliente=orden_r.cliente, sede_id=orden_r.sede_id)
    if request.method == "POST":
        op.operador = current_user
        errores = _guardar_d2(op, nueva=True)
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            db.session.add(op)
            db.session.commit()
            flash(f"Orden de producción {op.consecutivo} creada.", "ok")
            return redirect(url_for("ordenes.d2_detalle", oid=op.id))
    return render_template("d2/form.html", op=op, orden_r=orden_r, nueva=True,
                           **_valores_form(op), **_catalogos_d2())


@bp.route("/ordenes-produccion/<int:oid>/editar", methods=["GET", "POST"])
@login_required
@requiere("d2_editar")
def d2_editar(oid):
    op = db.get_or_404(OrdenProduccion, oid)
    if request.method == "POST":
        errores = _guardar_d2(op, nueva=False)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            db.session.commit()
            flash("Orden de producción actualizada.", "ok")
            return redirect(url_for("ordenes.d2_detalle", oid=op.id))
    return render_template("d2/form.html", op=op, orden_r=op.orden_reencauche, nueva=False,
                           **_valores_form(op), **_catalogos_d2())


@bp.route("/ordenes-produccion/<int:oid>")
@login_required
@requiere("d2_ver")
def d2_detalle(oid):
    op = db.get_or_404(OrdenProduccion, oid)
    verificar_cliente(op)
    return render_template("d2/detalle.html", op=op)


@bp.app_errorhandler(403)
def prohibido(_e):
    return render_template("error.html", mensaje="No tiene permiso para esta acción."), 403


@bp.app_errorhandler(404)
def no_encontrado(_e):
    return render_template("error.html", mensaje="No se encontró la página o el documento."), 404


@bp.app_context_processor
def ctx():
    return {"puede": puede}
