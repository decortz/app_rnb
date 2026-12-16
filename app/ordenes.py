"""D1 Orden de reencauche y D2 Orden de producción (una fila por llanta)."""
from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from . import db
from .exportar import exportar, filas_tabla
from .models import (PLANTAS, RECHAZO_OBVIO, TIPOS_SERVICIO, CatalogoFVU, CatalogoLlantas,
                     CatalogoReencauche, Cliente, D1OrdenReencauche, D2OrdenProduccion, ahora, hoy)
from .permisos import puede, requiere
from .storage import guardar_archivo, guardar_firma

bp = Blueprint("ordenes", __name__)


# ---------------------------------------------------------------- utilidades

def filas(prefijo, campos):
    """Lee filas repetidas del formulario: prefijo_campo[] -> lista de dicts (omite vacías)."""
    columnas = {c: request.form.getlist(f"{prefijo}_{c}[]") for c in campos}
    n = max((len(v) for v in columnas.values()), default=0)
    resultado = []
    for i in range(n):
        fila = {c: (columnas[c][i].strip() if i < len(columnas[c]) else "") for c in campos}
        if any(v for k, v in fila.items() if k != "tipo"):
            resultado.append(fila)
    return resultado


def fecha(v):
    return v.strftime("%Y-%m-%d %H:%M") if v else ""


def es_cliente():
    return current_user.rol == "cliente"


def verificar_cliente(cliente_id):
    if es_cliente() and cliente_id != current_user.cliente_id:
        abort(403)


def clientes_activos():
    return Cliente.query.filter_by(activo=True).order_by(Cliente.nombre).all()


def rines():
    """El rin siempre sale del catálogo de reencauche."""
    valores = db.session.query(CatalogoReencauche.rin).filter(CatalogoReencauche.rin.isnot(None)) \
        .distinct().all()
    return sorted({v[0].strip() for v in valores if v[0] and v[0].strip()},
                  key=lambda r: (len(r), r))


def marcas_y_medidas():
    """{marca: [medidas]} desde catalogo_llantas."""
    resultado = {}
    for marca, medida in db.session.query(CatalogoLlantas.marca, CatalogoLlantas.dimension):
        if marca:
            resultado.setdefault(marca.strip(), set())
            if medida:
                resultado[marca.strip()].add(medida.strip())
    return {m: sorted(v) for m, v in sorted(resultado.items())}


def bandas():
    return CatalogoReencauche.query.order_by(CatalogoReencauche.marca, CatalogoReencauche.diseno,
                                             CatalogoReencauche.referencia).all()


def bandas_json():
    return [{"id": b.id, "texto": str(b), "rin": (b.rin or "").strip()} for b in bandas()]


def codigos_fvu():
    return CatalogoFVU.query.order_by(CatalogoFVU.codigo).all()


@bp.route("/")
@login_required
def inicio():
    return render_template("inicio.html")


@bp.route("/api/sedes/<int:cliente_id>")
@login_required
def api_sedes(cliente_id):
    verificar_cliente(cliente_id)
    c = db.get_or_404(Cliente, cliente_id)
    return jsonify(c.nombres_sedes)


# ---------------------------------------------------------------- D1 Orden de reencauche

@bp.route("/d1")
@login_required
@requiere("d1_ver")
def d1_lista():
    q = D1OrdenReencauche.query
    if es_cliente():
        q = q.filter_by(cliente_id=current_user.cliente_id)
    ordenes = q.order_by(D1OrdenReencauche.id.desc()).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        return exportar(filas_tabla(ordenes), "d1_orden_reencauche", formato)
    ops = {}
    for d1_id, numero in db.session.query(D2OrdenProduccion.d1_id, D2OrdenProduccion.numero_op) \
            .distinct():
        ops.setdefault(d1_id, set()).add(numero)
    return render_template("d1/lista.html", ordenes=ordenes, ops=ops)


@bp.route("/d1/nueva", methods=["GET", "POST"])
@login_required
@requiere("d1_crear")
def d1_nueva():
    lista_rines = rines()
    if request.method == "POST":
        errores = []
        cliente = current_user.cliente if es_cliente() else \
            db.session.get(Cliente, request.form.get("cliente_id", type=int) or 0)
        if not cliente or not cliente.activo:
            errores.append("Seleccione el cliente.")
        sede = request.form.get("sede", "").strip()
        if sede and cliente and sede not in cliente.nombres_sedes:
            errores.append("La sede no corresponde al cliente.")
        items = []
        for i, f in enumerate(filas("item", ["rin", "cantidad"]), 1):
            try:
                cant = int(f["cantidad"])
            except ValueError:
                cant = 0
            if f["rin"] not in lista_rines or cant <= 0:
                errores.append(f"Línea {i}: elija el rin y una cantidad mayor a 0.")
            else:
                items.append({"rin": f["rin"], "cantidad": cant})
        if not items:
            errores.append("Agregue al menos una línea de rin y cantidad.")
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            o = D1OrdenReencauche(rtc=current_user, cliente=cliente, sede=sede or None,
                                  llantas_por_rin=items,
                                  cantidad_llantas=sum(i["cantidad"] for i in items),
                                  observaciones=request.form.get("observaciones", "").strip() or None)
            db.session.add(o)
            db.session.commit()
            flash(f"Orden de reencauche {o.consecutivo} creada.", "ok")
            return redirect(url_for("ordenes.d1_detalle", oid=o.id))
    return render_template("d1/form.html", clientes=[] if es_cliente() else clientes_activos(),
                           rines=lista_rines)


@bp.route("/d1/<int:oid>")
@login_required
@requiere("d1_ver")
def d1_detalle(oid):
    o = db.get_or_404(D1OrdenReencauche, oid)
    verificar_cliente(o.cliente_id)
    ops = sorted({n for (n,) in db.session.query(D2OrdenProduccion.numero_op)
                  .filter_by(d1_id=o.id).distinct()})
    return render_template("d1/detalle.html", o=o, ops=ops)


# ---------------------------------------------------------------- D2 Orden de producción

class OrdenP:
    """Una orden de producción: las filas de d2_orden_produccion con el mismo numero_op."""

    def __init__(self, numero_op, filas_d2):
        self.numero_op = numero_op
        self.filas = filas_d2
        self.cab = filas_d2[0]
        self.llantas = [f for f in filas_d2 if f.estado != RECHAZO_OBVIO]
        self.rechazos = [f for f in filas_d2 if f.estado == RECHAZO_OBVIO]

    @property
    def consecutivo(self):
        return f"OP-{self.numero_op:05d}"

    def por_servicio(self):
        conteo = {t: 0 for t in TIPOS_SERVICIO}
        for ll in self.llantas:
            conteo[ll.tipo_servicio] = conteo.get(ll.tipo_servicio, 0) + 1
        return conteo


def cargar_op(numero_op):
    filas_d2 = D2OrdenProduccion.query.filter_by(numero_op=numero_op) \
        .order_by(D2OrdenProduccion.id).all()
    if not filas_d2:
        abort(404)
    verificar_cliente(filas_d2[0].cliente_id)
    return OrdenP(numero_op, filas_d2)


def _catalogos_d2():
    return dict(plantas=PLANTAS, marcas=marcas_y_medidas(), rines=rines(),
                bandas=bandas_json(), codigos=codigos_fvu(), tipos=TIPOS_SERVICIO)


def _validar_d2(cliente, op_actual=None):
    """Valida el formulario. Devuelve (errores, cabecera, llantas, rechazos)."""
    f = request.form
    errores = []
    cab = {"sede": f.get("sede", "").strip(), "planta": f.get("planta", "").strip(),
           "distribuidor": f.get("distribuidor", "").strip() or None,
           "observaciones": f.get("observaciones", "").strip() or None}
    if cab["sede"] not in cliente.nombres_sedes:
        errores.append("Seleccione la sede / patio del cliente.")
    if cab["planta"] not in PLANTAS:
        errores.append("Seleccione la planta.")

    servicios = [t for t in f.getlist("servicio") if t in TIPOS_SERVICIO]
    if not servicios:
        errores.append("Elija el servicio: Reencauche, PAT o los dos.")
    cantidades = {}
    for t in servicios:
        try:
            cantidades[t] = int(f.get(f"cant_{t}", ""))
        except ValueError:
            cantidades[t] = -1
        if cantidades[t] < 0:
            errores.append(f"Indique la cantidad de llantas de {t} (0 o más).")

    catalogo = marcas_y_medidas()
    lista_rines = set(rines())
    llantas, series = [], set()
    for i, r in enumerate(filas("ll", ["tipo", "serie", "marca", "medida", "rin", "banda"]), 1):
        banda = db.session.get(CatalogoReencauche, int(r["banda"])) if r["banda"].isdigit() else None
        if r["tipo"] not in servicios or not r["serie"]:
            errores.append(f"Llanta {i}: escriba la serie.")
            continue
        if r["marca"] not in catalogo or r["medida"] not in catalogo.get(r["marca"], []):
            errores.append(f"Llanta {i}: elija marca y medida del catálogo de llantas.")
            continue
        if r["rin"] not in lista_rines:
            errores.append(f"Llanta {i}: elija el rin.")
            continue
        if not banda or (banda.rin and banda.rin.strip() != r["rin"]):
            errores.append(f"Llanta {i}: elija una banda para rin {r['rin']}.")
            continue
        serie = r["serie"].upper()
        if serie in series:
            errores.append(f"Llanta {i}: la serie {serie} está repetida.")
            continue
        series.add(serie)
        llantas.append(dict(tipo_servicio=r["tipo"], serie=serie, marca=r["marca"],
                            medida=r["medida"], rin=r["rin"], banda_id=banda.id,
                            banda_solicitada=str(banda)))
    for t in servicios:
        n = sum(1 for d in llantas if d["tipo_servicio"] == t)
        if cantidades.get(t, -1) >= 0 and n != cantidades[t]:
            errores.append(f"{t}: indicó {cantidades[t]} llanta(s) pero hay {n} con datos completos.")

    if op_actual:
        for ll in op_actual.llantas:
            if ll.serie not in series and ll.estado != "Recolectada":
                errores.append(f"La llanta {ll.serie} ya está en '{ll.estado}' y no se puede quitar.")

    codigos = {c.codigo for c in codigos_fvu()}
    rechazos = []
    for i, r in enumerate(filas("rz", ["serie", "codigo", "obs"]), 1):
        if r["codigo"] not in codigos:
            errores.append(f"Rechazo {i}: elija el código del catálogo FVU.")
            continue
        rechazos.append(dict(serie=r["serie"].upper() or None, codigo_rechazo=r["codigo"],
                             observacion_llanta=r["obs"] or None))
    if not llantas and not rechazos:
        errores.append("Registre al menos una llanta recibida o un rechazo.")

    cab["firma_nombre"] = f.get("firma_nombre", "").strip() or None
    firma = f.get("firma_data", "")
    foto = request.files.get("foto")
    tenia = bool(op_actual and (op_actual.cab.firma_url or op_actual.cab.foto_url))
    if not op_actual and not ((cab["firma_nombre"] and firma) or (foto and foto.filename)):
        errores.append("Falta la firma del cliente (nombre y firma) o la foto de la hoja firmada.")
    if firma and not cab["firma_nombre"]:
        errores.append("Escriba el nombre del responsable del cliente que firma.")
    if not errores and (firma or (foto and foto.filename)):
        try:
            carpeta = f"d2/{cliente.id}"
            if firma:
                cab["firma_url"] = guardar_firma(firma, carpeta)
            if foto and foto.filename:
                cab["foto_url"] = guardar_archivo(foto, carpeta)
        except Exception as e:  # noqa: BLE001
            errores.append(f"No se pudo guardar la firma o la foto: {e}")
    elif tenia:
        cab["firma_url"], cab["foto_url"] = op_actual.cab.firma_url, op_actual.cab.foto_url
    return errores, cab, llantas, rechazos


def _valores_form(op=None):
    """Lo enviado (si hubo error) o lo guardado, para volver a mostrar el formulario."""
    f = request.form
    if request.method == "POST":
        cab = {k: f.get(k, "") for k in ("sede", "planta", "distribuidor", "observaciones",
                                          "firma_nombre")}
        ll = filas("ll", ["tipo", "serie", "marca", "medida", "rin", "banda"])
        rz = filas("rz", ["serie", "codigo", "obs"])
        servicios = f.getlist("servicio")
        cant = {t: f.get(f"cant_{t}", "") for t in TIPOS_SERVICIO}
    elif op:
        c = op.cab
        cab = {"sede": c.sede, "planta": c.planta, "distribuidor": c.distribuidor or "",
               "observaciones": c.observaciones or "", "firma_nombre": c.firma_nombre or ""}
        ll = [dict(tipo=x.tipo_servicio, serie=x.serie, marca=x.marca, medida=x.medida, rin=x.rin,
                   banda=str(x.banda_id or "")) for x in op.llantas]
        rz = [dict(serie=x.serie or "", codigo=x.codigo_rechazo, obs=x.observacion_llanta or "")
              for x in op.rechazos]
        conteo = op.por_servicio()
        servicios = [t for t, n in conteo.items() if n]
        cant = {t: (str(n) if n else "") for t, n in conteo.items()}
    else:
        cab, ll, rz, servicios, cant = {}, [], [], [], {t: "" for t in TIPOS_SERVICIO}
    return {"cab": cab, "filas_ll": ll, "filas_rz": rz, "servicios": servicios, "cant": cant}


@bp.route("/d2")
@login_required
@requiere("d2_ver")
def d2_lista():
    q = D2OrdenProduccion.query
    if es_cliente():
        q = q.filter_by(cliente_id=current_user.cliente_id)
    buscar = request.args.get("buscar", "").strip().upper()
    if buscar:
        numero = buscar.replace("OP-", "").lstrip("0")
        condicion = D2OrdenProduccion.serie.ilike(f"%{buscar}%")
        if numero.isdigit():
            condicion = condicion | (D2OrdenProduccion.numero_op == int(numero))
        q = q.filter(condicion)
    filas_d2 = q.order_by(D2OrdenProduccion.numero_op.desc(), D2OrdenProduccion.id).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        return exportar(filas_tabla(filas_d2), "d2_orden_produccion", formato)
    grupos = {}
    for fila in filas_d2:
        grupos.setdefault(fila.numero_op, []).append(fila)
    ordenes = [OrdenP(n, fs) for n, fs in grupos.items()]
    return render_template("d2/lista.html", ordenes=ordenes, buscar=buscar,
                           llantas_encontradas=filas_d2 if buscar else [])


@bp.route("/d2/nueva", methods=["GET", "POST"])
@login_required
@requiere("d2_crear")
def d2_nueva():
    d1_id = request.args.get("d1", type=int)
    if not d1_id:
        return render_template("d2/elegir_d1.html",
                               ordenes=D1OrdenReencauche.query
                               .order_by(D1OrdenReencauche.id.desc()).limit(200).all())
    d1 = db.get_or_404(D1OrdenReencauche, d1_id)
    if request.method == "POST":
        errores, cab, llantas, rechazos = _validar_d2(d1.cliente)
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            numero = (db.session.query(func.max(D2OrdenProduccion.numero_op)).scalar() or 0) + 1
            comun = dict(numero_op=numero, d1_id=d1.id, cliente_id=d1.cliente_id,
                         operador_id=current_user.id, fecha=ahora(), **cab)
            for d in llantas:
                db.session.add(D2OrdenProduccion(**comun, **d, estado="Recolectada"))
            for d in rechazos:
                db.session.add(D2OrdenProduccion(**comun, **d, estado=RECHAZO_OBVIO))
            db.session.commit()
            flash(f"Orden de producción OP-{numero:05d} creada.", "ok")
            return redirect(url_for("ordenes.d2_detalle", numero=numero))
    if not d1.cliente.nombres_sedes:
        flash("El cliente no tiene sedes: agréguelas en Clientes antes de crear la orden.", "error")
    return render_template("d2/form.html", d1=d1, cliente=d1.cliente, op=None, nueva=True,
                           **_valores_form(), **_catalogos_d2())


@bp.route("/d2/<int:numero>/editar", methods=["GET", "POST"])
@login_required
@requiere("d2_editar")
def d2_editar(numero):
    op = cargar_op(numero)
    if request.method == "POST":
        errores, cab, llantas, rechazos = _validar_d2(op.cab.cliente, op)
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            base = op.cab
            comun = dict(numero_op=numero, d1_id=base.d1_id, cliente_id=base.cliente_id,
                         operador_id=base.operador_id, fecha=base.fecha)
            existentes = {ll.serie: ll for ll in op.llantas}
            conservar = set()
            for d in llantas:
                ll = existentes.get(d["serie"])
                if ll is None:
                    ll = D2OrdenProduccion(**comun, estado="Recolectada")
                    db.session.add(ll)
                for k, v in {**cab, **d}.items():
                    setattr(ll, k, v)
                conservar.add(d["serie"])
            for ll in op.llantas:
                if ll.serie not in conservar:
                    db.session.delete(ll)
            for rz in op.rechazos:
                db.session.delete(rz)
            for d in rechazos:
                db.session.add(D2OrdenProduccion(**comun, **cab, **d, estado=RECHAZO_OBVIO))
            db.session.commit()
            flash("Orden de producción actualizada.", "ok")
            return redirect(url_for("ordenes.d2_detalle", numero=numero))
    return render_template("d2/form.html", d1=op.cab.d1, cliente=op.cab.cliente, op=op,
                           nueva=False, **_valores_form(op), **_catalogos_d2())


@bp.route("/d2/<int:numero>")
@login_required
@requiere("d2_ver")
def d2_detalle(numero):
    return render_template("d2/detalle.html", op=cargar_op(numero), hoy=hoy().isoformat())


@bp.route("/d2/<int:numero>/movimiento", methods=["POST"])
@login_required
@requiere("d2_movimientos")
def d2_movimiento(numero):
    """Ingreso a planta (con fecha) o entrega a producción de las llantas marcadas."""
    op = cargar_op(numero)
    accion = request.form.get("accion")
    ids = {int(x) for x in request.form.getlist("llanta") if x.isdigit()}
    elegidas = [ll for ll in op.llantas if ll.id in ids]
    if not elegidas:
        flash("Marque al menos una llanta.", "error")
        return redirect(url_for("ordenes.d2_detalle", numero=numero))
    if accion == "planta":
        try:
            dia = date.fromisoformat(request.form.get("fecha", ""))
        except ValueError:
            dia = None
        if not dia or dia > hoy() or dia < op.cab.fecha.date():
            flash("La fecha de ingreso a planta debe estar entre la fecha de la orden y hoy.", "error")
            return redirect(url_for("ordenes.d2_detalle", numero=numero))
        previo, nuevo = "Recolectada", "Ingresó a planta"
    elif accion == "produccion":
        previo, nuevo = "Ingresó a planta", "Ingresó a producción"
    else:
        abort(400)
    hechas, omitidas = 0, []
    for ll in elegidas:
        if ll.estado != previo:
            omitidas.append(ll.serie)
            continue
        ll.estado = nuevo
        if accion == "planta":
            ll.fecha_ingreso_planta = dia
        else:
            ll.fecha_ingreso_produccion = ahora()
        hechas += 1
    db.session.commit()
    if hechas:
        flash(f"{hechas} llanta(s) pasaron a '{nuevo}'.", "ok")
    if omitidas:
        flash(f"No se movieron (deben estar en '{previo}'): {', '.join(omitidas)}", "error")
    return redirect(url_for("ordenes.d2_detalle", numero=numero))


@bp.app_errorhandler(403)
def prohibido(_e):
    return render_template("error.html", mensaje="No tiene permiso para esta acción."), 403


@bp.app_errorhandler(404)
def no_encontrado(_e):
    return render_template("error.html", mensaje="No se encontró la página o el documento."), 404


@bp.app_errorhandler(413)
def muy_grande(_e):
    return render_template("error.html", mensaje="El archivo es demasiado grande (máximo 15 MB). "
                           "Tome la foto de nuevo o envíe una imagen más liviana."), 413


@bp.app_context_processor
def ctx():
    return {"puede": puede}
