"""Archivo de la factura (D4) y del documento de rechazo (D5) para subir al ERP.

Una fila por llanta con los datos de todos sus documentos (D1 a D6) y la materia prima usada.
Las columnas salen siempre todas y en el mismo orden, aunque estén vacías; las de parches van al
final, una por cada referencia. Para agregar, quitar o renombrar una columna basta con cambiar
las listas de este archivo; la materia prima está aparte, en MATERIA_PRIMA.
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .models import (CatalogoFVU, CatalogoMateriales, CatalogoReencauche, D2OrdenProduccion,
                     D4Factura, D6Remision)

# Separador decimal del CSV. Con coma, Excel en español no confunde 8,500 kg con 8500.
DECIMAL_CSV = ","


class Fila:
    """Documentos de una llanta. d1, d2, d3 y d6 pueden ser None."""

    def __init__(self, doc, dato, d2, d6, fvu, bandas):
        self.doc, self.dato, self.d2, self.d6, self.fvu = doc, dato, d2, d6, fvu
        self.d1 = d2.d1 if d2 else None
        self.d3 = d2.d3 if d2 else None
        self.banda = bandas.get(self.d3.banda_id) if self.d3 else None  # la aplicada, no la solicitada
        self.es_factura = isinstance(doc, D4Factura)


def _de(documento, campo):
    """Columna que copia un campo de uno de los documentos ('d2', 'planta')."""
    def leer(f):
        valor = f
        for parte in (documento + "." + campo).split("."):
            valor = getattr(valor, parte, None)
            if valor is None:
                return None
        return valor
    return leer


def _numero(v):
    try:
        return Decimal(str(v)) if v not in (None, "") else None
    except InvalidOperation:
        return None


def _rines(f):
    return " | ".join(f"{x['cantidad']} x {x['rin']}" for x in f.d1.llantas_por_rin or []) \
        if f.d1 else None


def _codigo_rechazo(f):
    return f.d3.codigo_fvu if f.d3 else None


DOCUMENTO = [
    ("tipo_documento", lambda f: "Factura" if f.es_factura else "Documento de rechazo"),
    ("consecutivo", _de("doc", "consecutivo")),
    ("numero_factura", _de("doc", "numero_factura")),
    ("fecha_documento", lambda f: f.doc.fecha_factura if f.es_factura else f.doc.fecha),
    ("registrado_por", _de("doc", "creado_por.nombre")),
    ("observaciones_documento", _de("doc", "observaciones")),
    ("precio_llanta", lambda f: _numero(f.dato.get("precio"))),
    ("cliente_nit", _de("doc", "cliente.nit")),
    ("cliente_nombre", _de("doc", "cliente.nombre")),
    ("cliente_direccion", _de("doc", "cliente.direccion")),
    ("cliente_ciudad", _de("doc", "cliente.ciudad")),
    ("cliente_correo", _de("doc", "cliente.correo_contacto")),
    ("cliente_telefono", _de("doc", "cliente.telefono_contacto")),
]
ORDEN_REENCAUCHE = [
    ("orden_reencauche", _de("d1", "consecutivo")),
    ("or_fecha", _de("d1", "fecha")),
    ("or_creada_por", _de("d1", "rtc.nombre")),
    ("or_sede", _de("d1", "sede")),
    ("or_cantidad_llantas", _de("d1", "cantidad_llantas")),
    ("or_llantas_por_rin", _rines),
    ("or_observaciones", _de("d1", "observaciones")),
]
ORDEN_PRODUCCION = [
    ("orden_produccion", _de("d2", "consecutivo")),
    ("op_fecha", _de("d2", "fecha")),
    ("planta", _de("d2", "planta")),
    ("sede", _de("d2", "sede")),
    ("distribuidor", _de("d2", "distribuidor")),
    ("operador_logistico", _de("d2", "operador.nombre")),
    ("tipo_servicio", _de("d2", "tipo_servicio")),
    ("serie", lambda f: f.d2.serie if f.d2 else f.dato.get("serie")),
    ("marca_carcasa", _de("d2", "marca")),
    ("medida", _de("d2", "medida")),
    ("rin", _de("d2", "rin")),
    ("diseno_original", _de("d2", "diseno_original")),
    ("banda_solicitada", _de("d2", "banda_solicitada")),
    ("estado_llanta", _de("d2", "estado")),
    ("fecha_ingreso_planta", _de("d2", "fecha_ingreso_planta")),
    ("fecha_ingreso_produccion", _de("d2", "fecha_ingreso_produccion")),
    ("op_observaciones", _de("d2", "observaciones")),
    ("op_firma_cliente", _de("d2", "firma_nombre")),
    ("op_firma_archivo", _de("d2", "firma_url")),
    ("op_foto_archivo", _de("d2", "foto_url")),
]
FICHA_TRABAJO = [
    ("ficha_trabajo", _de("d3", "consecutivo")),
    ("codigo_producto", _de("d3", "codigo_producto")),
    ("dot", _de("d3", "dot")),
    ("serial", _de("d3", "serial")),
    ("resultado", _de("d3", "resultado")),
    ("codigo_fvu", _codigo_rechazo),
    ("descripcion_fvu", lambda f: f.fvu.get(_codigo_rechazo(f))),
    ("fecha_inicio_produccion", _de("d3", "fecha_inicio")),
    ("fecha_finalizacion", _de("d3", "fecha_finalizacion")),
    ("supervisor", _de("d3", "supervisor.nombre")),
    ("ficha_observaciones", _de("d3", "observaciones")),
]
REMISION = [
    ("remision", _de("d6", "consecutivo")),
    ("remision_fecha", _de("d6", "fecha")),
    ("remision_creada_por", _de("d6", "creado_por.nombre")),
    ("fecha_entrega", _de("d6", "fecha_entrega")),
    ("entregado_por", _de("d6", "entregado_por.nombre")),
    ("recibido_por", _de("d6", "firma_nombre")),
    ("remision_observaciones", _de("d6", "observaciones")),
    ("remision_firma_archivo", _de("d6", "firma_url")),
    ("remision_foto_archivo", _de("d6", "foto_url")),
]
# Lo que guarda hoy la ficha de trabajo. Se ajusta aquí cuando llegue la base de recetas.
MATERIA_PRIMA = [
    ("banda_codigo", _de("d3", "banda_codigo")),
    ("banda_marca", _de("banda", "marca")),
    ("banda_diseno", _de("banda", "diseno")),
    ("banda_ancho", _de("d3", "ancho_banda")),
    ("banda_lote", _de("d3", "lote_banda")),
    ("banda_kg", _de("d3", "peso_banda")),
    ("caucho_kg", _de("d3", "caucho_kg")),
    ("goma_kg", _de("d3", "goma_kg")),
    ("cemento_kg", _de("d3", "cemento_kg")),
    ("disolvente_kg", _de("d3", "disolvente_kg")),
]
COLUMNAS = (DOCUMENTO + ORDEN_REENCAUCHE + ORDEN_PRODUCCION + FICHA_TRABAJO + REMISION
            + MATERIA_PRIMA)


def _parches_de(f):
    return {str(p["referencia"]): p["cantidad"] for p in (f.d3.parches if f.d3 else None) or []}


def _referencias_parches(filas):
    """Las del catálogo más las usadas en estas llantas (por si alguna ya se quitó de él)."""
    refs = {(m.referencia or "").strip() for m in CatalogoMateriales.query.filter(
        CatalogoMateriales.materia_prima.ilike("parche%"))}
    for f in filas:
        refs |= _parches_de(f).keys()
    return sorted(refs - {""}, key=lambda r: (len(r), r))


def _celda(v, formato):
    if isinstance(v, Decimal) and formato != "xlsx":
        return f"{v:f}".replace(".", DECIMAL_CSV)
    if isinstance(v, datetime):
        return v.replace(microsecond=0)
    return v


def filas_erp(documentos, formato="csv"):
    """Filas para exportar() a partir de facturas o documentos de rechazo."""
    ids = {ll["d2_id"] for d in documentos for ll in d.llantas or []}
    ordenes = {d.numero_op for d in documentos}
    d2 = {x.id: x for x in D2OrdenProduccion.query.filter(D2OrdenProduccion.id.in_(ids))}
    d6 = {ll["d2_id"]: r for r in D6Remision.query.filter(D6Remision.numero_op.in_(ordenes))
          for ll in r.llantas or []}
    fvu = {c.codigo: c.descripcion for c in CatalogoFVU.query}
    aplicadas = {x.d3.banda_id for x in d2.values() if x.d3}
    bandas = {b.id: b for b in CatalogoReencauche.query.filter(CatalogoReencauche.id.in_(aplicadas))}
    filas = [Fila(d, ll, d2.get(ll["d2_id"]), d6.get(ll["d2_id"]), fvu, bandas)
             for d in documentos for ll in d.llantas or []]
    parches = _referencias_parches(filas)
    resultado = []
    for f in filas:
        fila = {nombre: _celda(leer(f), formato) for nombre, leer in COLUMNAS}
        usados = _parches_de(f)
        fila.update({f"parche_{r}": usados.get(r, 0) for r in parches})
        resultado.append(fila)
    return resultado
