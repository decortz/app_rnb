import os

from . import db
from .models import MateriaPrima, Parche, Usuario

PARCHES = ["8", "20", "22", "35", "40", "42", "44", "46"]
MATERIAS_PRIMAS = ["Caucho", "Goma", "Cemento", "Disolvente", "Orbicushion"]


def init_db():
    db.create_all()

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
        u = Usuario(nombre="Administrador", email=email.lower(), rol="admin")
        u.set_password(pwd)
        db.session.add(u)

    db.session.commit()
