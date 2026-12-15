"""D3 Ficha de trabajo: una por llanta, la llena el supervisor de planta al terminar."""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import db
from .exportar import exportar
from .models import (Banda, ConsumoMateria, ConsumoParche, DisenoOriginal, FichaTrabajo, LlantaOP,
                     MateriaPrima, Parche, PuestoTrabajo)
from .ordenes import activos, fecha, filas, id_valido
from .permisos import requiere

bp = Blueprint("fichas", __name__, url_prefix="/fichas")

RESULTADOS = ["Finalizada", "Rechazada"]
# Solo el reencauche pasa por ficha de trabajo; el PAT (garantía) tendrá su propio flujo
SERVICIO_FICHA = "Reencauche"


def kg(valor, etiqueta, errores):
    """Convierte un peso en kg (acepta coma decimal). Vacío -> None."""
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


def _catalogos():
    return dict(disenos=activos(DisenoOriginal, DisenoOriginal.nombre),
                bandas=activos(Banda, Banda.marca),
                puestos=activos(PuestoTrabajo, PuestoTrabajo.nombre),
                materias=activos(MateriaPrima, MateriaPrima.nombre),
                parches=activos(Parche, Parche.id), resultados=RESULTADOS)


def _guardar(ficha):
    f = request.form
    errores = []
    for campo, etiqueta in (("codigo_producto", "Código de producto terminado solicitado"),
                            ("dot", "DOT"), ("serial", "Serial interno")):
        if not f.get(campo, "").strip():
            errores.append(f"{etiqueta} es obligatorio.")
    diseno = id_valido(DisenoOriginal, f.get("diseno_original_id"))
    if not diseno:
        errores.append("Elija el diseño original de la llanta.")
    resultado = f.get("resultado")
    if resultado not in RESULTADOS:
        errores.append("Elija el estado final: llanta finalizada o rechazo.")

    banda = id_valido(Banda, f.get("banda_id")) if f.get("banda_id") else None
    peso_banda = kg(f.get("peso_banda"), "Peso de la banda", errores)
    puesto = id_valido(PuestoTrabajo, f.get("puesto_rechazo_id")) if f.get("puesto_rechazo_id") else None
    codigo_fvu = f.get("codigo_fvu", "").strip().upper()
    if resultado == "Finalizada":
        if not banda:
            errores.append("Elija el código de la banda aplicada.")
        if not peso_banda:
            errores.append("Escriba el peso de la banda en kg.")
        codigo_fvu, puesto = "", None
    elif resultado == "Rechazada":
        if not codigo_fvu:
            errores.append("Escriba el código FVU del rechazo.")
        if not puesto:
            errores.append("Elija el puesto donde se rechazó.")

    consumos = []
    for m in activos(MateriaPrima, MateriaPrima.nombre):
        v = kg(f.get(f"mat_{m.id}"), m.nombre, errores)
        if v:
            consumos.append(ConsumoMateria(materia=m, kg=v))

    parches, vistos = [], set()
    for i, r in enumerate(filas("pa", ["parche", "cantidad"]), 1):
        p = id_valido(Parche, r["parche"])
        try:
            n = int(r["cantidad"])
        except ValueError:
            n = 0
        if not p or n <= 0:
            errores.append(f"Parche {i}: elija la referencia y una cantidad mayor a 0.")
        elif p.id in vistos:
            errores.append(f"Parche {i}: la referencia {p.referencia} está repetida.")
        else:
            vistos.add(p.id)
            parches.append(ConsumoParche(parche=p, cantidad=n))

    if errores:
        return errores

    ficha.codigo_producto = f["codigo_producto"].strip().upper()
    ficha.diseno_original = diseno
    ficha.dot = f["dot"].strip().upper()
    ficha.serial = f["serial"].strip().upper()
    ficha.banda = banda
    ficha.ancho_banda = banda.ancho if banda else None
    ficha.peso_banda = peso_banda
    ficha.lote_banda = f.get("lote_banda", "").strip().upper() or None
    ficha.resultado = resultado
    ficha.codigo_fvu = codigo_fvu or None
    ficha.puesto_rechazo = puesto
    ficha.observaciones = f.get("observaciones", "").strip() or None
    ficha.consumos = consumos
    ficha.parches = parches
    ficha.llanta.estado = resultado
    return []


def _valores(ficha):
    """Lo enviado (si hubo error) o lo guardado, como textos para el formulario."""
    if request.method == "POST":
        v = {k: request.form.get(k, "") for k in request.form}
        pa = filas("pa", ["parche", "cantidad"])
    else:
        v = {"codigo_producto": ficha.codigo_producto, "diseno_original_id": ficha.diseno_original_id,
             "dot": ficha.dot, "serial": ficha.serial,
             "banda_id": ficha.banda_id or ficha.llanta.banda_id,  # por defecto la solicitada
             "peso_banda": ficha.peso_banda, "lote_banda": ficha.lote_banda,
             "resultado": ficha.resultado, "codigo_fvu": ficha.codigo_fvu,
             "puesto_rechazo_id": ficha.puesto_rechazo_id, "observaciones": ficha.observaciones}
        for c in ficha.consumos:
            v[f"mat_{c.materia_id}"] = c.kg
        pa = [{"parche": c.parche_id, "cantidad": c.cantidad} for c in ficha.parches]
    v = {k: "" if x is None else str(x) for k, x in v.items()}
    pa = [{k: str(x) for k, x in r.items()} for r in pa]
    return {"v": v, "filas_pa": pa}


@bp.route("/")
@login_required
@requiere("d3_ver")
def lista():
    fichas = FichaTrabajo.query.order_by(FichaTrabajo.id.desc()).all()
    formato = request.args.get("formato")
    if formato in ("csv", "xlsx"):
        return exportar([_fila_export(x) for x in fichas], "fichas_trabajo", formato)
    pendientes = LlantaOP.query.filter_by(estado="Ingresó a producción",
                                          tipo_servicio=SERVICIO_FICHA) \
        .order_by(LlantaOP.fecha_ingreso_produccion).all()
    return render_template("d3/lista.html", fichas=fichas, pendientes=pendientes)


def _fila_export(x):
    ll, op = x.llanta, x.llanta.orden
    fila = {
        "Ficha": x.consecutivo, "Orden producción": op.consecutivo,
        "Orden reencauche": op.orden_reencauche.consecutivo, "NIT": op.cliente.nit,
        "Cliente": op.cliente.razon_social, "Serie": ll.serie, "Marca carcasa": ll.marca.nombre,
        "Medida": ll.medida.nombre, "Rin": ll.rin.nombre, "Banda solicitada": str(ll.banda),
        "Código producto terminado": x.codigo_producto, "Diseño original": x.diseno_original.nombre,
        "DOT": x.dot, "Serial": x.serial,
        "Código banda aplicada": x.banda.codigo if x.banda else "",
        "Ancho banda": x.ancho_banda or "", "Peso banda (kg)": x.peso_banda or "",
        "Lote banda": x.lote_banda or "", "Resultado": x.resultado,
        "Código FVU": x.codigo_fvu or "",
        "Puesto rechazo": x.puesto_rechazo.nombre if x.puesto_rechazo else "",
        "Inicio producción": fecha(ll.fecha_ingreso_produccion),
        "Finalización": fecha(x.fecha_finalizacion), "Supervisor": x.supervisor.nombre,
    }
    for m in MateriaPrima.query.order_by(MateriaPrima.nombre).all():
        fila[f"{m.nombre} (kg)"] = sum((c.kg for c in x.consumos if c.materia_id == m.id), 0) or ""
    for p in Parche.query.order_by(Parche.id).all():
        fila[f"Parche {p.referencia}"] = sum(c.cantidad for c in x.parches if c.parche_id == p.id) or ""
    fila["Observaciones"] = x.observaciones or ""
    return fila


@bp.route("/nueva/<int:llanta_id>", methods=["GET", "POST"])
@login_required
@requiere("d3_crear")
def nueva(llanta_id):
    llanta = db.get_or_404(LlantaOP, llanta_id)
    if llanta.ficha:
        return redirect(url_for("fichas.detalle", fid=llanta.ficha.id))
    if llanta.estado != "Ingresó a producción" or llanta.tipo_servicio != SERVICIO_FICHA:
        flash("La ficha se llena cuando la llanta de reencauche ya ingresó a producción.", "error")
        return redirect(url_for("fichas.lista"))
    ficha = FichaTrabajo(llanta_id=llanta.id)
    ficha.llanta = llanta
    if request.method == "POST":
        with db.session.no_autoflush:
            errores = _guardar(ficha)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            ficha.supervisor = current_user
            ficha.fecha_finalizacion = datetime.now()
            db.session.add(ficha)
            db.session.commit()
            flash(f"Ficha de trabajo {ficha.consecutivo} guardada.", "ok")
            return redirect(url_for("fichas.detalle", fid=ficha.id))
    return render_template("d3/form.html", ficha=ficha, llanta=llanta, nueva=True,
                           **_valores(ficha), **_catalogos())


@bp.route("/<int:fid>/editar", methods=["GET", "POST"])
@login_required
@requiere("d3_editar")
def editar(fid):
    ficha = db.get_or_404(FichaTrabajo, fid)
    if ficha.llanta.estado not in RESULTADOS:
        flash("La llanta ya avanzó a facturación o entrega; la ficha no se puede modificar.", "error")
        return redirect(url_for("fichas.detalle", fid=fid))
    if request.method == "POST":
        with db.session.no_autoflush:
            errores = _guardar(ficha)
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "error")
        else:
            db.session.commit()
            flash("Ficha de trabajo actualizada.", "ok")
            return redirect(url_for("fichas.detalle", fid=fid))
    return render_template("d3/form.html", ficha=ficha, llanta=ficha.llanta, nueva=False,
                           **_valores(ficha), **_catalogos())


@bp.route("/<int:fid>")
@login_required
@requiere("d3_ver")
def detalle(fid):
    ficha = db.get_or_404(FichaTrabajo, fid)
    if ficha is None:
        abort(404)
    return render_template("d3/detalle.html", ficha=ficha, ll=ficha.llanta, op=ficha.llanta.orden)
