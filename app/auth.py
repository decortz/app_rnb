import os

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from . import db
from .models import PLANTAS, ROLES, ROLES_PLANTA, Cliente, Usuario, ahora
from .permisos import requiere

bp = Blueprint("auth", __name__)


def es_propietario(u):
    """El usuario de ADMIN_EMAIL: dueño de la app. Ningún otro administrador lo puede modificar."""
    return bool(u and u.email and u.email == os.environ.get("ADMIN_EMAIL", "").strip().lower())


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("ordenes.inicio"))
    if request.method == "POST":
        u = Usuario.query.filter_by(email=request.form["email"].strip().lower()).first()
        if u and u.activo and u.check_password(request.form["password"]):
            login_user(u, remember=True)
            return redirect(request.args.get("next") or url_for("ordenes.inicio"))
        flash("Correo o contraseña incorrectos.", "error")
    return render_template("auth/login.html")


@bp.route("/recuperar", methods=["GET", "POST"])
def recuperar():
    """El usuario pide el cambio de contraseña; el administrador la asigna desde Usuarios.
    El mensaje es el mismo exista o no el correo, para no revelar qué cuentas existen."""
    if request.method == "POST":
        u = Usuario.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.activo:
            u.solicitud_clave = ahora()
            db.session.commit()
        return render_template("auth/recuperar.html", enviado=True)
    return render_template("auth/recuperar.html", enviado=False)


@bp.before_app_request
def exigir_cambio_de_clave():
    """Quien entra con una contraseña temporal debe cambiarla antes de seguir."""
    if (current_user.is_authenticated and current_user.cambiar_clave
            and request.endpoint not in ("auth.cambiar_clave", "auth.logout", "static", "salud")):
        flash("Por seguridad, cambie la contraseña temporal antes de continuar.", "error")
        return redirect(url_for("auth.cambiar_clave"))


@bp.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/cuenta/clave", methods=["GET", "POST"])
@login_required
def cambiar_clave():
    if request.method == "POST":
        if not current_user.check_password(request.form["actual"]):
            flash("La contraseña actual no es correcta.", "error")
        elif len(request.form["nueva"]) < 8:
            flash("La nueva contraseña debe tener al menos 8 caracteres.", "error")
        else:
            current_user.set_password(request.form["nueva"])
            current_user.cambiar_clave = False
            current_user.solicitud_clave = None
            db.session.commit()
            flash("Contraseña actualizada.", "ok")
            return redirect(url_for("ordenes.inicio"))
    return render_template("auth/clave.html")


@bp.route("/usuarios")
@login_required
@requiere("usuarios")
def usuarios():
    todos = Usuario.query.order_by(Usuario.nombre).all()
    solicitudes = sorted((u for u in todos if u.solicitud_clave), key=lambda u: u.solicitud_clave)
    return render_template("usuarios/lista.html", es_propietario=es_propietario,
                           usuarios=todos, solicitudes=solicitudes,
                           sin_planta=usuarios_sin_planta())


def solicitudes_pendientes():
    """Cantidad de solicitudes de contraseña, para el aviso del menú."""
    return Usuario.query.filter(Usuario.solicitud_clave.isnot(None)).count()


def usuarios_sin_planta():
    """Usuarios activos que deben tener planta y no la tienen: no ven ningún documento."""
    return Usuario.query.filter(Usuario.rol.in_(ROLES_PLANTA), Usuario.activo.is_(True),
                                Usuario.planta.is_(None)).order_by(Usuario.nombre).all()


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
@bp.route("/usuarios/<int:uid>", methods=["GET", "POST"])
@login_required
@requiere("usuarios")
def usuario_form(uid=None):
    u = db.session.get(Usuario, uid) if uid else Usuario()
    if u is None:
        abort(404)
    if es_propietario(u) and not es_propietario(current_user):
        abort(403)
    if request.method == "POST":
        f = request.form
        email = f["email"].strip().lower()
        otro = Usuario.query.filter_by(email=email).first()
        if otro and otro.id != u.id:
            flash("Ya existe un usuario con ese correo.", "error")
        elif es_propietario(u) and (f["rol"] != "admin" or "activo" not in f or email != u.email):
            flash("La cuenta del propietario debe seguir activa, como administrador y con el mismo "
                  "correo (el correo se cambia en la variable ADMIN_EMAIL de Railway).", "error")
        elif f["rol"] not in ROLES:
            flash("Rol no válido.", "error")
        elif f["rol"] == "cliente" and not f.get("cliente_id"):
            flash("Un usuario cliente debe estar asociado a un cliente.", "error")
        elif f["rol"] in ROLES_PLANTA and f.get("planta") not in PLANTAS:
            flash(f"Un usuario {ROLES[f['rol']]} debe estar asignado a una planta.", "error")
        elif not uid and len(f.get("password", "")) < 8:
            flash("La contraseña debe tener al menos 8 caracteres.", "error")
        else:
            u.nombre = f["nombre"].strip()
            u.email = email
            u.rol = f["rol"]
            u.cliente_id = int(f["cliente_id"]) if f["rol"] == "cliente" else None
            u.planta = f["planta"] if f["rol"] in ROLES_PLANTA else None
            u.activo = "activo" in f
            if f.get("password"):
                u.set_password(f["password"])
                u.solicitud_clave = None
                # Si el administrador la asigna a otra persona, es temporal: se cambia al entrar
                u.cambiar_clave = u.id != current_user.id
            if not uid:
                db.session.add(u)
            db.session.commit()
            flash("Usuario guardado.", "ok")
            return redirect(url_for("auth.usuarios"))
    clientes = Cliente.query.filter_by(activo=True).order_by(Cliente.nombre).all()
    return render_template("usuarios/form.html", u=u, clientes=clientes, plantas=PLANTAS,
                           roles_planta=sorted(ROLES_PLANTA))
