"""D3 Ficha de trabajo: una por llanta de reencauche, la llena el supervisor de planta."""
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import db
from .buscador import LIMITE, Busqueda, opciones_buscador
from .exportar import descargar_documento, exportar, filas_tabla
from .models import (SERVICIOS_CON_BANDA, CatalogoMateriales, CatalogoReencauche,
                     D2OrdenProduccion, D3FichaTrabajo, ahora)
from .ordenes import codigos_fvu, filas
from .permisos import filtrar_planta, requiere, verificar_planta

bp = Blueprint("fichas", __name__, url_prefix="/d3")

RESULTADOS = ["Finalizada", "Rechazada"]
MATERIAS_KG = [("caucho_kg", "Caucho"), ("goma_kg", "Goma"), ("cemento_kg", "Cemento"),
               ("disolvente_kg", "Disolvente")]


def kg(valor, etiqueta, errores):
    """Peso en kg (acepta coma decimal). Vacío -> None."""
    valor = (valor or "").strip().replace(",", ".")
    if not valor:
        return None
    try:
        v = Decimal(valor)
    except InvalidOperation:
        errores.append(f"{etiqueta}: escriba un número en kg.")
        return None
    if v < 0 or v > 1000:
        errores.append(f"{etiqueta}: el peso debe estar entre 0 y 1000 kg.")
        return None
    return v


def bandas_para(llanta):
    return [b for b in CatalogoReencauche.query.order_by(CatalogoReencauche.marca,
                                                         CatalogoReencauche.referencia)
            if not b.rin or b.rin.strip() == (llanta.rin or "")]


def parches():
    filas_p = CatalogoMateriales.query.filter(CatalogoMateriales.materia_prima.ilike("parche%"),
                                              CatalogoMateriales.referencia.isnot(None)).all()
    return sorted({p.referencia.strip() for p in filas_p if p.referencia.strip()},
                  key=lambda r: (len(r), r))


def _catalogos(llanta):
    return dict(bandas=bandas_para(llanta), parches=parches(),
                codigos=codigos_fvu(), resultados=RESULTADOS, materias=MATERIAS_KG)


def _guardar(ficha, llanta):
    f = request.form
    errores = []
    for campo, etiqueta in (("codigo_producto", "Código de producto terminado solicitado"),
                            ("dot", "DOT"), ("serial", "Serial interno")):
        if not f.get(campo, "").strip():
            errores.append(f"{etiqueta} es obligatorio.")
    resultado = f.get("resultado")
    if resultado not in RESULTADOS:
        errores.append("Elija el estado final: llanta terminada o rechazo.")

    banda = None
    if f.get("banda_id", "").isdigit():
        banda = next((b for b in bandas_para(llanta) if b.id == int(f["banda_id"])), None)
    peso_banda = kg(f.get("peso_banda"), "Peso de la banda", errores)
    codigo_fvu = f.get("codigo_fvu", "").strip()
    if resultado == "Finalizada":
        if not banda:
            errores.append("Elija la banda aplicada.")
        if not peso_banda:
            errores.append("Escriba el peso de la banda en kg.")
        codigo_fvu = ""
    elif resultado == "Rechazada" and codigo_fvu not in {c.codigo for c in codigos_fvu()}:
        errores.append("Elija el código FVU del rechazo.")

    pesos = {campo: kg(f.get(campo), nombre, errores) for campo, nombre in MATERIAS_KG}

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
    ficha.codigo_producto = f["codigo_producto"].strip().upper()
    ficha.dot = f["dot"].strip().upper()
    ficha.serial = f["serial"].strip().upper()
    ficha.banda_id = banda.id if banda else None
    ficha.banda_codigo = banda.referencia if banda else None
    ficha.ancho_banda = banda.dimension if banda else None
    ficha.peso_banda = peso_banda
    ficha.lote_banda = f.get("lote_banda", "").strip().upper() or None
    for campo, valor in pesos.items():
        setattr(ficha, campo, valor)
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
        v = {"codigo_producto": ficha.codigo_producto,
             "dot": ficha.dot, "serial": ficha.serial,
             "banda_id": ficha.banda_id or llanta.banda_id,  # por defecto la solicitada
             "peso_banda": ficha.peso_banda, "lote_banda": ficha.lote_banda,
             "resultado": ficha.resultado, "codigo_fvu": ficha.codigo_fvu,
             "observaciones": ficha.observaciones}
        for campo, _ in MATERIAS_KG:
            v[campo] = getattr(ficha, campo)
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
            q = q.filter(D3FichaTrabajo.banda_id == b.banda)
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
                           **_valores(ficha, llanta), **_catalogos(llanta))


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
                           **_valores(ficha, llanta), **_catalogos(llanta))


@bp.route("/<int:fid>")
@login_required
@requiere("d3_ver")
def detalle(fid):
    ficha = db.get_or_404(D3FichaTrabajo, fid)
    verificar_planta(ficha)
    if request.args.get("formato"):
        return descargar_documento(filas_tabla([ficha]), ficha.consecutivo)
    return render_template("d3/detalle.html", ficha=ficha, ll=ficha.d2, materias=MATERIAS_KG)
