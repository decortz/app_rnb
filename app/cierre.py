"""D4 Factura, D5 Documento de rechazo y D6 Remisión.

Cada documento guarda dentro de su fila la lista de llantas que incluye (copiadas de la D2 y
la D3) y cambia el estado de esas llantas en la D2.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from . import db
from .buscador import LIMITE, Busqueda, opciones_buscador
from .erp import filas_erp
from .exportar import descargar_documento, exportar, filas_documento, filas_tabla
from .models import D2OrdenProduccion, D4Factura, D5DocumentoRechazo, D6Remision, ahora, hoy
from .ordenes import cargar_op
from .permisos import filtrar_planta, puede, requiere, verificar_planta
from .storage import guardar_archivo, guardar_firma

bp = Blueprint("cierre", __name__)

DOCS = {
    "d4": dict(modelo=D4Factura, titulo="Facturas", icono="📄", nombre="factura",
               permiso="d4_crear", tabla="d4_factura",
               ayuda="Llantas finalizadas en la ficha de trabajo, pendientes de facturar.",
               pendientes="Órdenes de producción con llantas listas para facturar"),
    "d5": dict(modelo=D5DocumentoRechazo, titulo="Documentos de rechazo", icono="❌",
               nombre="documento de rechazo", permiso="d5_crear", tabla="d5_documento_rechazo",
               ayuda="Llantas rechazadas en la ficha de trabajo, pendientes de documento.",
               pendientes="Órdenes de producción con llantas rechazadas sin documento"),
    "d6": dict(modelo=D6Remision, titulo="Remisiones", icono="🚚", nombre="remisión",
               permiso="d6_crear", tabla="d6_remision",
               ayuda="Llantas con factura o documento de rechazo, pendientes de entregar.",
               pendientes="Órdenes de producción con llantas listas para entregar"),
}


def valor(texto):
    """Número escrito como 1234.5, 1.234,5 o 1234,5. Vacío -> None."""
    texto = (texto or "").strip().replace("$", "").replace(" ", "")
    if not texto:
        return None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    return Decimal(texto)


def _docs_de_op(modelo, numero_op):
    return modelo.query.filter_by(numero_op=numero_op).all()


def _mapa(docs, campo="consecutivo"):
    """{d2_id: número del documento} a partir de la lista de llantas de cada documento."""
    mapa = {}
    for d in docs:
        for ll in d.llantas or []:
            mapa[ll["d2_id"]] = getattr(d, campo)
    return mapa


def candidatas(tipo, op):
    """Llantas de la orden que pueden ir en un documento nuevo de este tipo."""
    if tipo == "d4":
        return [ll for ll in op.llantas if ll.estado == "Finalizada" and ll.d3]
    if tipo == "d5":
        return [ll for ll in op.llantas if ll.estado == "Rechazada" and ll.d3]
    en_remision = _mapa(_docs_de_op(D6Remision, op.numero_op))
    con_d5 = _mapa(_docs_de_op(D5DocumentoRechazo, op.numero_op))
    return [ll for ll in op.llantas if ll.id not in en_remision and (
        ll.estado == "En proceso de facturación" or
        (ll.estado == "En proceso de entrega" and ll.id in con_d5))]


def _estados_pendientes(tipo):
    return {"d4": ["Finalizada"], "d5": ["Rechazada"],
            "d6": ["En proceso de facturación", "En proceso de entrega"]}[tipo]


def ordenes_pendientes(tipo):
    """[(orden de producción, n° de llantas listas para este documento)]."""
    numeros = sorted({n for (n,) in filtrar_planta(
                          db.session.query(D2OrdenProduccion.numero_op), D2OrdenProduccion)
                      .filter(D2OrdenProduccion.estado.in_(_estados_pendientes(tipo)))
                      .distinct()})
    ordenes = [(op, len(candidatas(tipo, op))) for op in (cargar_op(n) for n in numeros)]
    return [(op, n) for op, n in ordenes if n]


def _buscar(tipo, b):
    modelo = DOCS[tipo]["modelo"]
    q = b.cliente_de(filtrar_planta(modelo.query, modelo), modelo.cliente_id)
    q = b.fechas(q, modelo.fecha_factura if tipo == "d4" else modelo.fecha)
    if b.banda:
        q = q.filter(modelo.numero_op.in_(b.ops_con_banda()))
    if b.texto:
        prefijo = {"d4": "FA", "d5": "DR", "d6": "RM"}[tipo]
        condicion = db.false()
        if b.texto.startswith("OP") and b.numero("OP"):
            condicion = modelo.numero_op == b.numero("OP")
        elif b.numero(prefijo):
            condicion = modelo.id == b.numero(prefijo)
        if tipo == "d4":
            condicion = condicion | (modelo.numero_factura == b.texto)
        q = q.filter(condicion)
    return q.order_by(modelo.id.desc()).limit(LIMITE).all()


@bp.route("/<tipo>/")
@login_required
@requiere("d456_ver")
def lista(tipo):
    if tipo not in DOCS:
        abort(404)
    conf = DOCS[tipo]
    b = Busqueda()
    resultados = _buscar(tipo, b) if b.activa else []
    if b.activa and request.args.get("formato") in ("csv", "xlsx"):
        formato = request.args["formato"]
        return exportar(filas_tabla(resultados) if tipo == "d6" else filas_erp(resultados, formato),
                        conf["tabla"], formato)
    pendientes = ordenes_pendientes(tipo) if puede(conf["permiso"]) else []
    por_entregar = []
    if tipo == "d6" and puede("d6_entregar"):
        por_entregar = filtrar_planta(D6Remision.query, D6Remision).filter(D6Remision.fecha_entrega.is_(None)) \
            .order_by(D6Remision.id).all()
    return render_template("cierre/lista.html", tipo=tipo, conf=conf, pendientes=pendientes,
                           por_entregar=por_entregar, resultados=resultados,
                           **opciones_buscador(con_banda=True))


@bp.route("/<tipo>/nuevo", methods=["GET", "POST"])
@login_required
def nuevo(tipo):
    if tipo not in DOCS:
        abort(404)
    conf = DOCS[tipo]
    if not puede(conf["permiso"]):
        abort(403)
    numero = request.args.get("op", type=int)
    if not numero:  # la orden se elige desde la cola de pendientes
        return redirect(url_for("cierre.lista", tipo=tipo))
    op = cargar_op(numero)
    llantas = candidatas(tipo, op)
    if request.method == "POST":
        errores, doc = _guardar(tipo, op, llantas)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            flash(f"{conf['nombre'].capitalize()} {doc.consecutivo} guardada.", "ok")
            return redirect(url_for("cierre.detalle", tipo=tipo, did=doc.id))
    facturas = _mapa(_docs_de_op(D4Factura, numero), "numero_factura")
    rechazos = _mapa(_docs_de_op(D5DocumentoRechazo, numero))
    return render_template("cierre/form.html", tipo=tipo, conf=conf, op=op, llantas=llantas,
                           facturas=facturas, rechazos=rechazos, hoy=hoy().isoformat(),
                           f=request.form)


def _guardar(tipo, op, candidatas_op):
    f = request.form
    ids = {int(x) for x in f.getlist("llanta") if x.isdigit()}
    elegidas = [ll for ll in candidatas_op if ll.id in ids]
    errores = [] if elegidas else ["Marque al menos una llanta."]
    base = dict(numero_op=op.numero_op, cliente_id=op.cab.cliente_id,
                creado_por_id=current_user.id,
                observaciones=f.get("observaciones", "").strip() or None)

    if tipo == "d4":
        numero = f.get("numero_factura", "").strip().upper()
        if not numero:
            errores.append("Escriba el número de la factura del software contable.")
        elif D4Factura.query.filter_by(numero_factura=numero).first():
            errores.append(f"La factura {numero} ya está registrada.")
        try:
            dia = date.fromisoformat(f.get("fecha_factura", ""))
        except ValueError:
            dia = None
            errores.append("Escriba la fecha de la factura.")
        lista, total = [], Decimal(0)
        for ll in elegidas:
            try:
                precio = valor(f.get(f"precio_{ll.id}", ""))
            except InvalidOperation:
                precio = None
                errores.append(f"Llanta {ll.serie}: el precio debe ser un número.")
            total += precio or 0
            lista.append({"d2_id": ll.id, "d3_id": ll.d3.id, "serie": ll.serie,
                          "medida": ll.medida, "rin": ll.rin,
                          "banda": ll.d3.banda_codigo or ll.banda_solicitada,
                          "codigo_producto": ll.d3.codigo_producto,
                          "precio": str(precio) if precio is not None else None})
        if errores:
            return errores, None
        doc = D4Factura(**base, numero_factura=numero, fecha_factura=dia, llantas=lista,
                        valor_total=total, fecha_registro=ahora())
        nuevo_estado = "En proceso de facturación"

    elif tipo == "d5":
        if errores:
            return errores, None
        lista = [{"d2_id": ll.id, "d3_id": ll.d3.id, "serie": ll.serie, "medida": ll.medida,
                  "rin": ll.rin, "codigo_fvu": ll.d3.codigo_fvu} for ll in elegidas]
        doc = D5DocumentoRechazo(**base, llantas=lista, fecha=ahora())
        nuevo_estado = "En proceso de entrega"

    else:
        if errores:
            return errores, None
        facturas = _mapa(_docs_de_op(D4Factura, op.numero_op), "numero_factura")
        rechazos = _mapa(_docs_de_op(D5DocumentoRechazo, op.numero_op))
        lista = [{"d2_id": ll.id, "d3_id": ll.d3.id if ll.d3 else None, "serie": ll.serie,
                  "medida": ll.medida, "rin": ll.rin,
                  "resultado": ll.d3.resultado if ll.d3 else None,
                  "factura": facturas.get(ll.id), "documento_rechazo": rechazos.get(ll.id)}
                 for ll in elegidas]
        doc = D6Remision(**base, sede=op.cab.sede, llantas=lista, fecha=ahora(),
                         facturas=", ".join(sorted({x["factura"] for x in lista if x["factura"]})),
                         documentos_rechazo=", ".join(sorted({x["documento_rechazo"] for x in lista
                                                              if x["documento_rechazo"]})))
        nuevo_estado = "En proceso de entrega"

    for ll in elegidas:
        ll.estado = nuevo_estado
    db.session.add(doc)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return ["No se pudo guardar: el número ya existe."], None
    return [], doc


@bp.route("/<tipo>/<int:did>")
@login_required
@requiere("d456_ver")
def detalle(tipo, did):
    if tipo not in DOCS:
        abort(404)
    doc = db.get_or_404(DOCS[tipo]["modelo"], did)
    verificar_planta(doc)
    if request.args.get("formato"):  # una fila por llanta
        filas = filas_documento(doc, "llantas") if tipo == "d6" else \
            filas_erp([doc], request.args["formato"])
        return descargar_documento(filas, doc.consecutivo)
    return render_template("cierre/detalle.html", tipo=tipo, conf=DOCS[tipo], doc=doc)


@bp.route("/d6/<int:did>/entregar", methods=["POST"])
@login_required
@requiere("d6_entregar")
def entregar(did):
    """Firma del cliente al recibir: las llantas pasan a 'Entregada'."""
    doc = db.get_or_404(D6Remision, did)
    verificar_planta(doc)
    if doc.fecha_entrega:
        flash("Esta remisión ya fue entregada.", "error")
        return redirect(url_for("cierre.detalle", tipo="d6", did=did))
    nombre = request.form.get("firma_nombre", "").strip()
    firma = request.form.get("firma_data", "")
    foto = request.files.get("foto")
    if not ((nombre and firma) or (foto and foto.filename)):
        flash("Falta la firma del cliente (nombre y firma) o la foto de la remisión firmada.", "error")
        return redirect(url_for("cierre.detalle", tipo="d6", did=did))
    try:
        if firma:
            doc.firma_url = guardar_firma(firma, f"d6/{doc.id}")
        if foto and foto.filename:
            doc.foto_url = guardar_archivo(foto, f"d6/{doc.id}")
    except Exception as e:  # noqa: BLE001
        flash(f"No se pudo guardar la firma o la foto: {e}", "error")
        return redirect(url_for("cierre.detalle", tipo="d6", did=did))
    doc.firma_nombre = nombre or None
    doc.entregado_por_id = current_user.id
    doc.fecha_entrega = ahora()
    ids = [x["d2_id"] for x in doc.llantas]
    for ll in D2OrdenProduccion.query.filter(D2OrdenProduccion.id.in_(ids)):
        ll.estado = "Entregada"
    db.session.commit()
    flash("Entrega registrada: las llantas quedaron como 'Entregada'.", "ok")
    return redirect(url_for("cierre.detalle", tipo="d6", did=did))
