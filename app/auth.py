from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from . import db
from .models import ROLES, Cliente, Usuario
from .permisos import requiere

bp = Blueprint("auth", __name__)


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
            db.session.commit()
            flash("Contraseña actualizada.", "ok")
            return redirect(url_for("ordenes.inicio"))
    return render_template("auth/clave.html")


@bp.route("/usuarios")
@login_required
@requiere("usuarios")
def usuarios():
    return render_template("usuarios/lista.html",
                           usuarios=Usuario.query.order_by(Usuario.nombre).all())


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
@bp.route("/usuarios/<int:uid>", methods=["GET", "POST"])
@login_required
@requiere("usuarios")
def usuario_form(uid=None):
    u = db.session.get(Usuario, uid) if uid else Usuario()
    if request.method == "POST":
        f = request.form
        email = f["email"].strip().lower()
        otro = Usuario.query.filter_by(email=email).first()
        if otro and otro.id != u.id:
            flash("Ya existe un usuario con ese correo.", "error")
        elif f["rol"] not in ROLES:
            flash("Rol no válido.", "error")
        elif f["rol"] == "cliente" and not f.get("cliente_id"):
            flash("Un usuario cliente debe estar asociado a un cliente.", "error")
        elif not uid and len(f.get("password", "")) < 8:
            flash("La contraseña debe tener al menos 8 caracteres.", "error")
        else:
            u.nombre = f["nombre"].strip()
            u.email = email
            u.rol = f["rol"]
            u.cliente_id = int(f["cliente_id"]) if f["rol"] == "cliente" else None
            u.activo = "activo" in f
            if f.get("password"):
                u.set_password(f["password"])
            if not uid:
                db.session.add(u)
            db.session.commit()
            flash("Usuario guardado.", "ok")
            return redirect(url_for("auth.usuarios"))
    clientes = Cliente.query.filter_by(activo=True).order_by(Cliente.razon_social).all()
    return render_template("usuarios/form.html", u=u, clientes=clientes)
