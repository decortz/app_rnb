"""Consultas sobre catalogo_reencauche (base única de bandas y productos).

Las medidas se escriben de varias formas ("295/80" con rin 22.5, "295/80R22.5", "12.00-20"):
clave_medida las lleva a una sola para saber qué filas del catálogo sirven para cada llanta.
"""
import re

from .models import CatalogoReencauche

MEDIDA = re.compile(r"^(\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?(?:Z?[R-](\d+(?:\.\d+)?))?")


def _n(texto):
    return f"{float(texto):g}"


def clave_medida(medida, rin):
    """'295/80' y '22.5' -> '295/80R22.5'. None si la medida no se entiende."""
    m = MEDIDA.match(re.sub(r"\s", "", (medida or "").upper().replace(",", ".")))
    rin = re.search(r"\d+(?:\.\d+)?", (rin or "").replace(",", "."))
    rin = rin.group() if rin else (m and m.group(3))
    if not m or not rin:
        return None
    ancho = float(m.group(1))
    if ancho >= 700 and not m.group(2):  # 1200-20 es 12.00-20
        ancho /= 100
    return f"{ancho:g}" + (f"/{_n(m.group(2))}" if m.group(2) else "") + f"R{_n(rin)}"


def confirmadas():
    """Combinaciones que la app puede ofrecer."""
    return CatalogoReencauche.query.filter_by(estado="confirmada").order_by(
        CatalogoReencauche.marca, CatalogoReencauche.producto_diseno,
        CatalogoReencauche.codigo_producto, CatalogoReencauche.ancho_banda).all()


def para_medida(medida, rin, filas=None):
    """(filas que sirven para la llanta, si son de su medida exacta). Si la medida no está en el
    catálogo devuelve las del mismo rin, para no dejar la llanta sin opciones."""
    filas = confirmadas() if filas is None else filas
    clave = clave_medida(medida, rin)
    exactas = [f for f in filas if clave and clave_medida(f.dimension, f.rin) == clave]
    if exactas:
        return exactas, True
    return [f for f in filas if (f.rin or "").strip() == (rin or "").strip()], False


def rines():
    valores = {(r or "").strip() for (r,) in CatalogoReencauche.query.filter_by(
        estado="confirmada").with_entities(CatalogoReencauche.rin).distinct()}
    return sorted(valores - {""}, key=lambda r: (len(r), r))


def disenos():
    """Diseños de producto terminado, para los filtros de búsqueda."""
    return sorted({d for (d,) in CatalogoReencauche.query.filter_by(estado="confirmada")
                   .with_entities(CatalogoReencauche.producto_diseno).distinct() if d})


def nombre_diseno(marca, diseno):
    return " ".join(x for x in (marca, diseno) if x)


def solicitables(medidas):
    """Marca y diseño que se pueden pedir en la D2 para cada medida y rin:
    {"295/80|22.5": [["RECAMIC|XMZ2", "RECAMIC XMZ2"], ...]}. Lo que no está aquí se busca por
    rin en {"22.5": [...]}."""
    def opciones(filas):
        return sorted({(f"{f.marca or ''}|{f.producto_diseno}",
                        nombre_diseno(f.marca, f.producto_diseno)) for f in filas
                       if f.producto_diseno}, key=lambda o: o[1])
    filas = confirmadas()
    por_clave, por_rin = {}, {}
    for f in filas:
        por_clave.setdefault(clave_medida(f.dimension, f.rin), []).append(f)
        por_rin.setdefault((f.rin or "").strip(), []).append(f)
    por_clave = {k: opciones(v) for k, v in por_clave.items() if k}
    resultado = {r: opciones(v) for r, v in por_rin.items() if r}
    for medida in medidas:
        for rin in por_rin:
            exactas = por_clave.get(clave_medida(medida, rin))
            if exactas:
                resultado[f"{medida}|{rin}"] = exactas
    return resultado
