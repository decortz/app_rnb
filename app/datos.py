"""Subir / exportar datos.

- Exportar: el usuario elige qué documentos (D1 a D6) descargar y los filtra por cliente,
  marca de la carcasa, diseño de banda y fechas. Sale un Excel con una hoja por documento o
  un ZIP con un CSV por documento.
- Subir: carga por CSV de los catálogos (Costos e inventarios y administrador) y de los
  clientes con sus sedes (solo administrador). Si alguna fila tiene un error, no se guarda
  nada y se muestra el número de cada fila con su problema.
"""
import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from . import db
from .buscador import llantas_con_diseno
from .catalogos import CATALOGOS, validar_combinacion
from .erp import filas_erp
from .exportar import exportar_varios, filas_tabla
from .models import (ESTADOS_REENCAUCHE, CatalogoFVU, CatalogoLlantas, Cliente,
                     D1OrdenReencauche, D2OrdenProduccion, D3FichaTrabajo, D4Factura,
                     D5DocumentoRechazo, D6Remision)
from .permisos import filtrar_planta, puede
from .reencauche import disenos as disenos_de_banda

bp = Blueprint("datos", __name__, url_prefix="/datos")

# clave: (nombre, modelo, columna de fecha, permiso para verlo)
DOCUMENTOS = {
    "d1": ("D1 Órdenes de reencauche", D1OrdenReencauche, "fecha", "d1_ver"),
    "d2": ("D2 Órdenes de producción", D2OrdenProduccion, "fecha", "d2_ver"),
    "d3": ("D3 Fichas de trabajo", D3FichaTrabajo, "fecha_finalizacion", "d3_ver"),
    "d4": ("D4 Facturas", D4Factura, "fecha_factura", "d456_ver"),
    "d5": ("D5 Documentos de rechazo", D5DocumentoRechazo, "fecha", "d456_ver"),
    "d6": ("D6 Remisiones", D6Remision, "fecha", "d456_ver"),
}
# Nombre de la hoja / archivo de cada documento (igual que la tabla en Supabase)
TABLAS = {k: v[1].__tablename__ for k, v in DOCUMENTOS.items()}

CLIENTES_COLUMNAS = ["nit", "nombre", "direccion", "ciudad", "correo_contacto",
                     "telefono_contacto", "sede_nombre", "sede_direccion", "sede_ciudad"]
MAX_ERRORES = 30


def es_cliente():
    return current_user.rol == "cliente"


def documentos_visibles():
    return {k: v for k, v in DOCUMENTOS.items() if puede(v[3])}


def catalogos_cargables():
    """Catálogos que este usuario puede subir por CSV (más los clientes, solo administrador)."""
    disponibles = {}
    if puede("catalogos_carga"):
        disponibles.update({k: v[0] for k, v in CATALOGOS.items()})
    if puede("clientes_carga"):
        disponibles["clientes"] = "Clientes y sedes"
    return disponibles


def puede_entrar():
    return bool(documentos_visibles() or catalogos_cargables())


# ---------------------------------------------------------------- exportar

def _dia(v):
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


def _filtrar(clave, filtros):
    nombre, modelo, campo_fecha, _ = DOCUMENTOS[clave]
    q = filtrar_planta(modelo.query, modelo)
    if filtros["cliente"]:
        q = q.filter(modelo.cliente_id == filtros["cliente"])
    col = getattr(modelo, campo_fecha)
    solo_dia = clave == "d4"  # fecha_factura no tiene hora
    if filtros["desde"]:
        d = filtros["desde"]
        q = q.filter(col >= (d if solo_dia else datetime.combine(d, time.min)))
    if filtros["hasta"]:
        d = filtros["hasta"] + timedelta(days=1)
        q = q.filter(col < (d if solo_dia else datetime.combine(d, time.min)))

    # Marca de la carcasa y diseño de banda: se buscan en las llantas de la D2 (y la D3)
    if filtros["marca"] or filtros["diseno_banda"]:
        llantas = llantas_con_diseno(filtros["diseno_banda"]) if filtros["diseno_banda"] \
            else D2OrdenProduccion.query
        if filtros["marca"]:
            llantas = llantas.filter(D2OrdenProduccion.marca == filtros["marca"])
        if clave == "d1":
            q = q.filter(modelo.id.in_(llantas.with_entities(D2OrdenProduccion.d1_id)))
        elif clave == "d2":
            q = q.filter(modelo.id.in_(llantas.with_entities(D2OrdenProduccion.id)))
        elif clave == "d3":
            q = q.filter(modelo.d2_id.in_(llantas.with_entities(D2OrdenProduccion.id)))
        else:
            q = q.filter(modelo.numero_op.in_(llantas.with_entities(D2OrdenProduccion.numero_op)))
    return q.order_by(modelo.id).all()


@bp.route("/", methods=["GET"])
@login_required
def inicio():
    if not puede_entrar():
        abort(403)
    docs = documentos_visibles()
    marcas = sorted({m for (m,) in db.session.query(CatalogoLlantas.marca).distinct() if m})
    clientes = [] if es_cliente() else Cliente.query.order_by(Cliente.nombre).all()
    return render_template("datos/inicio.html", docs=docs, marcas=marcas, disenos=disenos_de_banda(),
                           clientes=clientes, cargables=catalogos_cargables(),
                           columnas_clientes=CLIENTES_COLUMNAS, catalogos=CATALOGOS)


@bp.route("/exportar", methods=["POST"])
@login_required
def exportar_docs():
    docs = documentos_visibles()
    f = request.form
    elegidos = [k for k in f.getlist("doc") if k in docs]
    if not elegidos:
        flash("Elija al menos un documento para descargar.", "error")
        return redirect(url_for("datos.inicio"))
    filtros = {"cliente": current_user.cliente_id if es_cliente() else f.get("cliente", type=int),
               "marca": f.get("marca", "").strip(), "diseno_banda": f.get("diseno_banda", "").strip(),
               "desde": _dia(f.get("desde")), "hasta": _dia(f.get("hasta"))}
    if filtros["desde"] and filtros["hasta"] and filtros["desde"] > filtros["hasta"]:
        flash("La fecha 'desde' es posterior a 'hasta'.", "error")
        return redirect(url_for("datos.inicio"))
    formato = "xlsx" if f.get("formato") == "xlsx" else "csv"
    hojas = {}
    for k in elegidos:
        registros = _filtrar(k, filtros)
        # Factura y rechazo salen completos para el ERP: una fila por llanta con sus documentos
        hojas[TABLAS[k]] = filas_erp(registros, formato) if k in ("d4", "d5") \
            else filas_tabla(registros)
    return exportar_varios(hojas, "renoapp_documentos", formato)


# ---------------------------------------------------------------- subir

def _columnas(clave):
    return CLIENTES_COLUMNAS if clave == "clientes" else list(CATALOGOS[clave][2].keys())


@bp.route("/plantilla/<clave>")
@login_required
def plantilla(clave):
    """CSV vacío con los encabezados exactos que espera la carga."""
    if clave not in catalogos_cargables():
        abort(403)
    buf = io.StringIO()
    csv.writer(buf, delimiter=";").writerow(_columnas(clave))
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=plantilla_{clave}.csv"})


def _leer_csv(archivo):
    """Acepta CSV separado por ';' o ',' en UTF-8 (con o sin BOM) o Latin-1 (Excel)."""
    datos = archivo.read()
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = datos.decode("latin-1")
    primera = texto.splitlines()[0] if texto.strip() else ""
    separador = ";" if primera.count(";") >= primera.count(",") else ","
    lector = csv.DictReader(io.StringIO(texto), delimiter=separador)
    encabezados = [(h or "").strip().lower() for h in (lector.fieldnames or [])]
    filas = []
    for fila in lector:
        limpia = {(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()
                  if k is not None}
        if any(limpia.values()):
            filas.append(limpia)
    return encabezados, filas


def _valor(campo, tipo, oblig, texto, errores, n):
    if tipo == "estado":
        texto = texto.lower()
        if texto and texto not in ESTADOS_REENCAUCHE:
            errores.append(f"Fila {n}: '{campo}' debe ser {', '.join(ESTADOS_REENCAUCHE)}.")
            return None
    if oblig and not texto:
        errores.append(f"Fila {n}: falta '{campo}'.")
        return None
    if tipo == "numero" and texto:
        t = texto.replace("$", "").replace(" ", "")
        if "," in t:
            t = t.replace(".", "").replace(",", ".")
        try:
            return Decimal(t)
        except InvalidOperation:
            errores.append(f"Fila {n}: '{campo}' debe ser un número (escribió '{texto}').")
            return None
    return texto or None


def _cargar_catalogo(clave, filas):
    """Devuelve (errores, nuevos, actualizados, repetidos)."""
    _, modelo, campos, _ = CATALOGOS[clave]
    errores, registros = [], []
    for n, fila in enumerate(filas, start=2):  # la fila 1 son los encabezados
        datos = {c: _valor(c, tipo, oblig, fila.get(c, ""), errores, n)
                 for c, (_, tipo, oblig) in campos.items()}
        if clave == "fvu" and datos.get("codigo"):
            datos["codigo"] = datos["codigo"].upper()
        if clave == "reencauche":
            errores += [f"Fila {n}: {e}" for e in validar_combinacion(datos)]
        registros.append(datos)
    if errores:
        return errores, 0, 0, 0
    nuevos = actualizados = repetidos = 0
    if clave == "fvu":  # el código es único: si ya existe, se actualiza
        vistos = set()
        for d in registros:
            if d["codigo"] in vistos:
                errores.append(f"El código {d['codigo']} está repetido en el archivo.")
                continue
            vistos.add(d["codigo"])
            existente = db.session.get(CatalogoFVU, d["codigo"])
            if existente:
                existente.descripcion, existente.categoria = d["descripcion"], d["categoria"]
                actualizados += 1
            else:
                db.session.add(CatalogoFVU(**d))
                nuevos += 1
        return errores, nuevos, actualizados, repetidos
    if clave == "reencauche":  # una fila por producto y banda: si ya existe, se actualiza
        existentes = {(r.codigo_producto, r.codigo_banda): r for r in modelo.query}
        vistos = set()
        for d in registros:
            llave = d["codigo_producto"], d["codigo_banda"] = (d["codigo_producto"] or "",
                                                               d["codigo_banda"] or "")
            if llave in vistos:
                errores.append(f"El producto {llave[0]} con la banda {llave[1]} está repetido en "
                               "el archivo.")
                continue
            vistos.add(llave)
            if llave in existentes:
                for campo, v in d.items():
                    setattr(existentes[llave], campo, v)
                actualizados += 1
            else:
                db.session.add(modelo(**d))
                nuevos += 1
        return errores, nuevos, actualizados, repetidos
    # Los demás catálogos: se agregan las filas; una fila idéntica a otra existente se omite
    existentes = {tuple(str(getattr(r, c) or "") for c in campos) for r in modelo.query.all()}
    for d in registros:
        llave = tuple(str(d[c] or "") for c in campos)
        if llave in existentes:
            repetidos += 1
            continue
        existentes.add(llave)
        db.session.add(modelo(**d))
        nuevos += 1
    return errores, nuevos, actualizados, repetidos


def _cargar_clientes(filas):
    """Una fila por sede; las filas con el mismo NIT son el mismo cliente.
    Si el NIT ya existe, se actualizan sus datos y se agregan las sedes nuevas."""
    errores, grupos = [], {}
    for n, fila in enumerate(filas, start=2):
        nit = fila.get("nit", "")
        if not nit or not fila.get("nombre"):
            errores.append(f"Fila {n}: NIT y nombre son obligatorios.")
            continue
        if not fila.get("sede_nombre"):
            errores.append(f"Fila {n}: falta 'sede_nombre' (cada fila es una sede del cliente).")
            continue
        g = grupos.setdefault(nit, {"datos": fila, "sedes": []})
        if fila["sede_nombre"].upper() in {s["nombre"].upper() for s in g["sedes"]}:
            errores.append(f"Fila {n}: la sede '{fila['sede_nombre']}' está repetida para el NIT {nit}.")
            continue
        g["sedes"].append({"nombre": fila["sede_nombre"], "direccion": fila.get("sede_direccion", ""),
                           "ciudad": fila.get("sede_ciudad", "")})
    if errores:
        return errores, 0, 0, 0
    nuevos = actualizados = 0
    for nit, g in grupos.items():
        c = Cliente.query.filter_by(nit=nit).first()
        if c is None:
            c = Cliente(nit=nit, sedes=[], activo=True)
            db.session.add(c)
            nuevos += 1
        else:
            actualizados += 1
        d = g["datos"]
        for campo in ("nombre", "direccion", "ciudad", "correo_contacto", "telefono_contacto"):
            if d.get(campo):
                setattr(c, campo, d[campo])
        sedes = list(c.sedes or [])
        actuales = {s["nombre"].upper() for s in sedes}
        sedes += [s for s in g["sedes"] if s["nombre"].upper() not in actuales]
        c.sedes, c.cantidad_sedes = sedes, len(sedes)
    return errores, nuevos, actualizados, 0


@bp.route("/subir", methods=["POST"])
@login_required
def subir():
    clave = request.form.get("catalogo", "")
    if clave not in catalogos_cargables():
        abort(403)
    archivo = request.files.get("archivo")
    if not archivo or not archivo.filename:
        flash("Elija el archivo CSV.", "error")
        return redirect(url_for("datos.inicio") + "#subir")
    if not archivo.filename.lower().endswith((".csv", ".txt")):
        flash("El archivo debe ser CSV. En Excel: Archivo > Guardar como > CSV.", "error")
        return redirect(url_for("datos.inicio") + "#subir")
    encabezados, filas = _leer_csv(archivo)
    esperadas = _columnas(clave)
    faltan = [c for c in esperadas if c not in encabezados]
    if faltan:
        flash(f"Al archivo le faltan las columnas: {', '.join(faltan)}. Descargue la plantilla "
              "y copie los datos en ella.", "error")
        return redirect(url_for("datos.inicio") + "#subir")
    if not filas:
        flash("El archivo no tiene filas con datos.", "error")
        return redirect(url_for("datos.inicio") + "#subir")
    if clave == "clientes":
        errores, nuevos, actualizados, repetidos = _cargar_clientes(filas)
    else:
        errores, nuevos, actualizados, repetidos = _cargar_catalogo(clave, filas)
    if errores:
        db.session.rollback()
        flash(f"No se guardó nada: el archivo tiene {len(errores)} error(es). Corríjalos y vuelva "
              "a subirlo.", "error")
        for e in errores[:MAX_ERRORES]:
            flash(e, "error")
        return redirect(url_for("datos.inicio") + "#subir")
    try:
        db.session.commit()
    except SQLAlchemyError as e:
        db.session.rollback()
        flash(f"La base de datos rechazó la carga: {str(getattr(e, 'orig', e)).splitlines()[0][:200]}",
              "error")
        return redirect(url_for("datos.inicio") + "#subir")
    partes = [f"{nuevos} nuevo(s)"]
    if actualizados:
        partes.append(f"{actualizados} actualizado(s)")
    if repetidos:
        partes.append(f"{repetidos} omitido(s) porque ya existían")
    nombre = "Clientes" if clave == "clientes" else CATALOGOS[clave][0]
    flash(f"{nombre}: carga terminada · " + " · ".join(partes) + ".", "ok")
    return redirect(url_for("datos.inicio") + "#subir")
