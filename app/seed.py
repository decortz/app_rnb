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

    # Primer administrador desde variables de entorno
    email = os.environ.get("ADMIN_EMAIL")
    pwd = os.environ.get("ADMIN_PASSWORD")
    if email and pwd and not Usuario.query.filter_by(email=email.lower()).first():
        u = Usuario(nombre="Propietario", email=email.lower(), rol="admin")
        u.set_password(pwd)
        db.session.add(u)

    db.session.commit()
