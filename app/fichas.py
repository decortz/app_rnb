"""D3 Ficha de trabajo: una por llanta de reencauche, la llena el supervisor de planta."""
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import db
from .buscador import LIMITE, Busqueda, opciones_buscador
from .exportar import descargar_documento, exportar, filas_tabla
from .models import (SERVICIOS_CON_BANDA, CatalogoMateriales, D2OrdenProduccion,
                     D3FichaTrabajo, ahora)
from .ordenes import codigos_fvu, filas
from .permisos import filtrar_planta, requiere, verificar_planta
from .reencauche import para_medida

bp = Blueprint("fichas", __name__, url_prefix="/d3")

RESULTADOS = ["Finalizada", "Rechazada"]
# Receta: campo (el mismo en catalogo_reencauche y en la ficha) y nombre
MATERIAS_KG = [("cojin_riven_kg", "Cojín / Riven"), ("cordon_ralen_kg", "Cordón / Ralen"),
               ("orbic_rimen_kg", "Orbic / Rimen"), ("cemento_renit_kg", "Cemento / Renit")]


def _combinacion(codigo_producto, producto_diseno, marca, dimension, codigo_banda, banda_diseno,
                 ancho, peso_banda, receta):
    """Una opción de la ficha: producto + banda, con los textos de las listas y sus consumos."""
    ancho = f"{float(ancho):g}" if ancho else ""  # 241.000 -> 241
    return dict(
        codigo_producto=codigo_producto, producto_diseno=producto_diseno or "", marca=marca or "-",
        codigo_banda=codigo_banda, banda_diseno=banda_diseno or "", ancho=ancho or "-",
        marca_texto=marca or "Sin marca", ancho_texto=f"{ancho} mm" if ancho else "Sin ancho",
        producto_texto=" · ".join(x for x in (codigo_producto, producto_diseno, dimension) if x),
        banda_texto=" · ".join(x for x in (codigo_banda, banda_diseno) if x),
        peso_banda=peso_banda, **{c: receta.get(c) for c, _ in MATERIAS_KG})


def combinaciones(llanta, ficha):
    """(opciones para esta llanta, si el catálogo tiene su medida exacta). Al editar, la combinación
    guardada conserva los datos de la ficha aunque el catálogo haya cambiado después."""
    filas_c, exacta = para_medida(llanta.medida, llanta.rin)
    opciones = {}
    for c in filas_c:
        opciones[c.codigo_producto, c.codigo_banda] = _combinacion(
            c.codigo_producto, c.producto_diseno, c.marca, c.dimension, c.codigo_banda,
            c.banda_diseno, c.ancho_banda, c.peso_banda_kg,
            {m: getattr(c, m) for m, _ in MATERIAS_KG})
    if ficha.producto_diseno and ficha.banda_codigo:
        llave = ficha.codigo_producto, ficha.banda_codigo
        opciones[llave] = _combinacion(
            ficha.codigo_producto, ficha.producto_diseno, ficha.producto_marca, llanta.medida,
            ficha.banda_codigo, ficha.banda_diseno, ficha.ancho_banda, ficha.peso_banda,
            {m: getattr(ficha, m) for m, _ in MATERIAS_KG})
    return list(opciones.values()), exacta


def parches():
    filas_p = CatalogoMateriales.query.filter(CatalogoMateriales.materia_prima.ilike("parche%"),
                                              CatalogoMateriales.referencia.isnot(None)).all()
    return sorted({p.referencia.strip() for p in filas_p if p.referencia.strip()},
                  key=lambda r: (len(r), r))


def _catalogos(llanta, ficha):
    opciones, exacta = combinaciones(llanta, ficha)
    # Decimal no se puede enviar al navegador: se escribe como se ve (8,5)
    opciones = [{k: f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
                 if isinstance(v, Decimal) else ("" if v is None else v)
                 for k, v in o.items()} for o in opciones]
    return dict(opciones=opciones, medida_exacta=exacta, parches=parches(),
                codigos=codigos_fvu(), resultados=RESULTADOS, materias=MATERIAS_KG)


def _guardar(ficha, llanta):
    f = request.form
    errores = []
    for campo, etiqueta in (("dot", "DOT"), ("serial", "Serial interno")):
        if not f.get(campo, "").strip():
            errores.append(f"{etiqueta} es obligatorio.")
    resultado = f.get("resultado")
    if resultado not in RESULTADOS:
        errores.append("Elija el estado final: llanta terminada o rechazo.")

    # La combinación decide el peso de la banda y la receta: no se leen del formulario.
    # Una llanta rechazada solo gasta materia prima si alcanzó a llevar banda.
    con_banda = resultado == "Finalizada" or "con_banda" in f
    producto, banda = f.get("codigo_producto", "").strip(), f.get("codigo_banda", "").strip()
    c = next((o for o in combinaciones(llanta, ficha)[0] if o["codigo_producto"] == producto
              and (not con_banda or o["codigo_banda"] == banda)), None)
    if con_banda:
        if not (producto and banda):
            errores.append("Elija el producto terminado y la banda aplicada.")
        elif not c:
            errores.append("Esa banda no se puede aplicar a ese producto en esta llanta.")
        elif not c["peso_banda"] or any(c[m] is None for m, _ in MATERIAS_KG):
            errores.append(f"A la banda {banda} o a la receta del producto {producto} les falta el "
                           "peso en el catálogo de reencauche. Pida a Costos e inventarios que lo "
                           "complete.")
    codigo_fvu = f.get("codigo_fvu", "").strip()
    if resultado == "Finalizada":
        codigo_fvu = ""
    elif resultado == "Rechazada" and codigo_fvu not in {x.codigo for x in codigos_fvu()}:
        errores.append("Elija el código FVU del rechazo.")

    lista_parches, vistos = [], set()
    referencias = set(parches())
    for i, r in enumerate(filas("pa", ["referencia", "cantidad"]), 1):
        try:
            n = int(r["cantidad"])
        except ValueError:
            n = 0
        if r["referencia"] not in referencias or n <= 0:
            errores.append(f"Parche {i}: elija la referencia y una cantidad mayor a 0.")
        elif r["referencia"] in vistos:
            errores.append(f"Parche {i}: la referencia {r['referencia']} está repetida.")
        else:
            vistos.add(r["referencia"])
            lista_parches.append({"referencia": r["referencia"], "cantidad": n})

    if errores:
        return errores

    # Heredados de la D2 (copia exacta)
    ficha.d2_id = llanta.id
    ficha.numero_op, ficha.cliente_id = llanta.numero_op, llanta.cliente_id
    ficha.serie, ficha.marca, ficha.medida, ficha.rin = llanta.serie, llanta.marca, llanta.medida, llanta.rin
    ficha.banda_solicitada = llanta.banda_solicitada
    ficha.diseno_original = llanta.diseno_original
    ficha.fecha_inicio = llanta.fecha_ingreso_produccion
    # Llenados por industria
    ficha.dot = f["dot"].strip().upper()
    ficha.serial = f["serial"].strip().upper()
    # Copiados del catálogo. Sin banda solo queda el producto solicitado, si se eligió.
    c = c or {}
    if not con_banda:
        c = {k: c.get(k) for k in ("codigo_producto", "producto_diseno", "marca")}
    sin_guion = {k: None if v == "-" else v for k, v in c.items()}  # "-" es el vacío de las listas
    ficha.codigo_producto = c.get("codigo_producto")
    ficha.producto_diseno = c.get("producto_diseno")
    ficha.producto_marca = sin_guion.get("marca")
    ficha.banda_codigo = c.get("codigo_banda")
    ficha.banda_diseno = c.get("banda_diseno")
    ficha.ancho_banda = sin_guion.get("ancho")
    ficha.peso_banda = c.get("peso_banda")
    for campo, _ in MATERIAS_KG:
        setattr(ficha, campo, c.get(campo))
    ficha.lote_banda = (f.get("lote_banda", "").strip().upper() or None) if con_banda else None
    ficha.parches = lista_parches
    ficha.resultado = resultado
    ficha.codigo_fvu = codigo_fvu or None
    ficha.observaciones = f.get("observaciones", "").strip() or None
    llanta.estado = resultado
    return []


def _valores(ficha, llanta):
    if request.method == "POST":
        v = {k: request.form.get(k, "") for k in request.form}
        pa = filas("pa", ["referencia", "cantidad"])
    else:
        v = {"codigo_producto": ficha.codigo_producto, "codigo_banda": ficha.banda_codigo,
             "dot": ficha.dot, "serial": ficha.serial,
             "con_banda": "1" if ficha.banda_codigo else "", "lote_banda": ficha.lote_banda,
             "resultado": ficha.resultado, "codigo_fvu": ficha.codigo_fvu,
             "observaciones": ficha.observaciones}
        if not ficha.id:  # por defecto, lo que pidió el cliente
            pedidos = {c["codigo_producto"] for c in combinaciones(llanta, ficha)[0]
                       if c["producto_diseno"] == llanta.diseno_solicitado
                       and c["marca"] == (llanta.marca_solicitada or "-")}
            if pedidos:
                v["marca"] = llanta.marca_solicitada or "-"
            if len(pedidos) == 1:
                v["codigo_producto"] = pedidos.pop()
        pa = list(ficha.parches or [])
    v = {k: "" if x is None else str(x) for k, x in v.items()}
    pa = [{k: str(x) for k, x in r.items()} for r in pa]
    return {"v": v, "filas_pa": pa}


@bp.route("/")
@login_required
@requiere("d3_ver")
def lista():
    b = Busqueda()
    resultados = []
    if b.activa:
        q = b.cliente_de(filtrar_planta(D3FichaTrabajo.query, D3FichaTrabajo),
                         D3FichaTrabajo.cliente_id)
        q = b.fechas(q, D3FichaTrabajo.fecha_finalizacion)
        if b.banda:
            q = q.filter(D3FichaTrabajo.producto_diseno == b.banda)
        if b.texto:
            t = f"%{b.texto}%"
            condicion = (D3FichaTrabajo.serie.ilike(t) | D3FichaTrabajo.serial.ilike(t)
                         | D3FichaTrabajo.dot.ilike(t))
            for prefijo, columna in (("FT", D3FichaTrabajo.id), ("OP", D3FichaTrabajo.numero_op)):
                if b.texto.startswith(prefijo) and b.numero(prefijo):
                    condicion = condicion | (columna == b.numero(prefijo))
            q = q.filter(condicion)
        resultados = q.order_by(D3FichaTrabajo.id.desc()).limit(LIMITE).all()
        if request.args.get("formato") in ("csv", "xlsx"):
            return exportar(filas_tabla(resultados), "d3_ficha_trabajo", request.args["formato"])
    pendientes = filtrar_planta(D2OrdenProduccion.query, D2OrdenProduccion).filter(
        D2OrdenProduccion.estado == "Ingresó a producción",
        D2OrdenProduccion.tipo_servicio.in_(SERVICIOS_CON_BANDA)) \
        .order_by(D2OrdenProduccion.fecha_ingreso_produccion).all()
    return render_template("d3/lista.html", resultados=resultados, pendientes=pendientes,
                           **opciones_buscador(con_banda=True))


@bp.route("/nueva/<int:d2_id>", methods=["GET", "POST"])
@login_required
@requiere("d3_crear")
def nueva(d2_id):
    llanta = db.get_or_404(D2OrdenProduccion, d2_id)
    verificar_planta(llanta)
    if llanta.d3:
        return redirect(url_for("fichas.detalle", fid=llanta.d3.id))
    if llanta.estado != "Ingresó a producción" or llanta.tipo_servicio not in SERVICIOS_CON_BANDA:
        flash("La ficha se llena cuando la llanta de reencauche o maquila ya ingresó a producción.",
              "error")
        return redirect(url_for("fichas.lista"))
    ficha = D3FichaTrabajo()
    if request.method == "POST":
        errores = _guardar(ficha, llanta)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            ficha.supervisor_id = current_user.id
            ficha.fecha_finalizacion = ahora()
            db.session.add(ficha)
            db.session.commit()
            flash(f"Ficha de trabajo {ficha.consecutivo} guardada.", "ok")
            return redirect(url_for("fichas.detalle", fid=ficha.id))
    return render_template("d3/form.html", ficha=ficha, llanta=llanta, nueva=True,
                           **_valores(ficha, llanta), **_catalogos(llanta, ficha))


@bp.route("/<int:fid>/editar", methods=["GET", "POST"])
@login_required
@requiere("d3_editar")
def editar(fid):
    ficha = db.get_or_404(D3FichaTrabajo, fid)
    verificar_planta(ficha)
    llanta = ficha.d2
    if llanta.estado not in RESULTADOS:
        flash("La llanta ya avanzó a facturación o entrega; la ficha no se puede modificar.", "error")
        return redirect(url_for("fichas.detalle", fid=fid))
    if request.method == "POST":
        errores = _guardar(ficha, llanta)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            db.session.commit()
            flash("Ficha de trabajo actualizada.", "ok")
            return redirect(url_for("fichas.detalle", fid=fid))
    return render_template("d3/form.html", ficha=ficha, llanta=llanta, nueva=False,
                           **_valores(ficha, llanta), **_catalogos(llanta, ficha))


@bp.route("/<int:fid>")
@login_required
@requiere("d3_ver")
def detalle(fid):
    ficha = db.get_or_404(D3FichaTrabajo, fid)
    verificar_planta(ficha)
    if request.args.get("formato"):
        return descargar_documento(filas_tabla([ficha]), ficha.consecutivo)
    return render_template("d3/detalle.html", ficha=ficha, ll=ficha.d2, materias=MATERIAS_KG)
