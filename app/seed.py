import os

from sqlalchemy import inspect, text

from . import db
from .models import MateriaPrima, Parche, Usuario

PARCHES = ["8", "20", "22", "35", "40", "42", "44", "46"]
MATERIAS_PRIMAS = ["Caucho", "Goma", "Cemento", "Disolvente", "Orbicushion"]


def agregar_columnas_faltantes():
    """create_all no modifica tablas existentes: agrega las columnas nuevas de los modelos.
    (No cambia tipos ni borra columnas; esos cambios se hacen a mano en Supabase.)"""
    insp = inspect(db.engine)
    for tabla in db.metadata.sorted_tables:
        if not insp.has_table(tabla.name):
            continue
        existentes = {c["name"] for c in insp.get_columns(tabla.name)}
        for col in tabla.columns:
            if col.name not in existentes:
                tipo = col.type.compile(dialect=db.engine.dialect)
                db.session.execute(text(f'ALTER TABLE "{tabla.name}" ADD COLUMN "{col.name}" {tipo}'))
    db.session.commit()


def proteger_tablas():
    """Supabase publica las tablas del esquema public por su API REST. Con RLS activado y sin
    políticas, esa API no puede leer ni escribir nada; la app entra con el usuario dueño de
    las tablas, que no está sujeto a RLS. Así solo la app (y el dueño en Supabase) tocan los datos."""
    if db.engine.dialect.name != "postgresql":
        return
    for tabla in db.metadata.sorted_tables:
        db.session.execute(text(f'ALTER TABLE "{tabla.name}" ENABLE ROW LEVEL SECURITY'))
    db.session.commit()


def init_db():
    db.create_all()
    agregar_columnas_faltantes()
    proteger_tablas()

    for ref in PARCHES:
        if not Parche.query.filter_by(referencia=ref).first():
            db.session.add(Parche(referencia=ref))
    for nombre in MATERIAS_PRIMAS:
        if not MateriaPrima.query.filter_by(nombre=nombre).first():
            db.session.add(MateriaPrima(nombre=nombre, unidad="kg"))

    db.session.commit()
    return preparar_propietario()


def preparar_propietario():
    """Crea la cuenta del propietario con ADMIN_EMAIL / ADMIN_PASSWORD si no existe.
    Con ADMIN_RESET_PASSWORD=1 le vuelve a poner la contraseña de ADMIN_PASSWORD (para
    recuperar el acceso; quitar la variable después). Devuelve el estado para /salud."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    pwd = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not email or not pwd:
        return "faltan las variables ADMIN_EMAIL y/o ADMIN_PASSWORD"
    u = Usuario.query.filter(db.func.lower(db.func.trim(Usuario.email)) == email).first()
    if u is None:
        u = Usuario(nombre="Propietario", email=email, rol="admin")
        u.set_password(pwd)
        db.session.add(u)
        db.session.commit()
        return "cuenta creada"
    estado = "cuenta existente"
    if u.email != email:  # corrige cuentas guardadas con espacios o mayúsculas
        u.email = email
        estado += " (correo corregido)"
    if not u.activo or u.rol != "admin":
        u.activo, u.rol = True, "admin"
        estado += " (reactivada como administrador)"
    if os.environ.get("ADMIN_RESET_PASSWORD", "").strip() in ("1", "si", "sí", "true"):
        u.set_password(pwd)
        estado += " (contraseña restablecida: quite ADMIN_RESET_PASSWORD)"
    db.session.commit()
    return estado



def revisar_esquema():
    """Compara las tablas de la base con los modelos. Devuelve diferencias que impiden guardar:
    columnas que la app espera y no existen, y columnas obligatorias que la app no conoce."""
    insp = inspect(db.engine)
    diferencias = []
    for tabla in db.metadata.sorted_tables:
        if not insp.has_table(tabla.name):
            diferencias.append(f"{tabla.name}: la tabla no existe")
            continue
        columnas = {c["name"]: c for c in insp.get_columns(tabla.name)}
        faltan = [c.name for c in tabla.columns if c.name not in columnas]
        if faltan:
            diferencias.append(f"{tabla.name}: faltan columnas {', '.join(faltan)}")
        conocidas = {c.name for c in tabla.columns}
        extra = [n for n, c in columnas.items()
                 if n not in conocidas and not c.get("nullable", True) and c.get("default") is None
                 and not c.get("autoincrement") and not c.get("identity")]
        if extra:
            diferencias.append(f"{tabla.name}: columnas obligatorias que la app no llena: "
                               f"{', '.join(extra)}")
        id_col = columnas.get("id")
        if id_col and db.engine.dialect.name == "postgresql" and id_col.get("default") is None and not id_col.get("identity") \
                and not id_col.get("autoincrement"):
            diferencias.append(f"{tabla.name}: la columna id no se numera sola")
    return diferencias
