"""Prueba del flujo de la Fase 1 con una base SQLite temporal.
Ejecutar: pytest -q
"""
import io
import os
import re

import pytest

PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
       "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


@pytest.fixture()
def app(tmp_path, monkeypatch):
    # TEST_DATABASE_URL permite correr la prueba contra un PostgreSQL vacío
    monkeypatch.setenv("DATABASE_URL", os.environ.get("TEST_DATABASE_URL")
                       or f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("ADMIN_EMAIL", "admin@test.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "clave12345")
    from app import create_app
    app = create_app()
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    app.static_folder = str(tmp_path)
    yield app


def entrar(c, email="admin@test.com", pwd="clave12345"):
    c.get("/logout")
    r = c.post("/login", data={"email": email, "password": pwd}, follow_redirects=True)
    assert r.status_code == 200 and "Salir" in r.get_data(as_text=True), "no pudo iniciar sesión"


def crear(c, clave, **datos):
    r = c.post(f"/catalogos/{clave}/nuevo", data={**datos, "activo": "on"}, follow_redirects=True)
    assert "Registro guardado" in r.get_data(as_text=True), r.get_data(as_text=True)[:500]


def test_flujo_completo(app):
    c = app.test_client()
    assert c.get("/").status_code == 302  # exige sesión
    entrar(c)

    # Catálogos
    crear(c, "clientes", nit="900123", razon_social="Transportes ABC", correo_contacto="a@b.co",
          telefono_contacto="3001234567", direccion="Calle 1")
    crear(c, "sedes", cliente_id="1", nombre="Patio Norte", ciudad="Bogotá")
    crear(c, "plantas", nombre="Planta 1", ciudad="Bogotá")
    crear(c, "marcas", nombre="Michelin")
    crear(c, "medidas", nombre="295/80")
    crear(c, "rines", nombre="22.5")
    crear(c, "bandas", marca="Michelin", diseno="XDE", codigo="B-01", ancho="230")
    crear(c, "disenos", nombre="XZE")
    crear(c, "puestos", nombre="Raspado")
    r = c.post("/catalogos/rines/nuevo", data={"nombre": "22.5", "activo": "on"}, follow_redirects=True)
    assert "Ya existe" in r.get_data(as_text=True)
    assert c.get("/catalogos/parches").get_data(as_text=True).count("<tr") == 9  # 8 parches + encabezado
    assert c.get("/catalogos/bandas?formato=xlsx").status_code == 200

    # Usuarios
    for email, rol, extra in [("rtc@t.com", "rtc", {}), ("op@t.com", "operador_logistico", {}),
                              ("sup@t.com", "supervisor_planta", {}),
                              ("cli@t.com", "cliente", {"cliente_id": "1"})]:
        r = c.post("/usuarios/nuevo", data={"nombre": rol, "email": email, "rol": rol,
                                            "password": "clave12345", "activo": "on", **extra},
                   follow_redirects=True)
        assert "Usuario guardado" in r.get_data(as_text=True)

    # D1 por el RTC
    entrar(c, "rtc@t.com")
    r = c.post("/ordenes-reencauche/nueva", data={"cliente_id": "1", "sede_id": "1",
                                                   "item_rin_id[]": ["1"], "item_cantidad[]": ["3"]},
               follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "OR-00001" in html and "creada" in html
    r = c.post("/ordenes-reencauche/nueva", data={"cliente_id": "1"}, follow_redirects=True)
    assert "al menos una línea" in r.get_data(as_text=True)
    assert c.get("/ordenes-produccion/nueva").status_code == 403  # el RTC no crea OP

    # D2 por el operador logístico
    entrar(c, "op@t.com")
    assert "OR-00001" in c.get("/ordenes-produccion/nueva").get_data(as_text=True)
    form = c.get("/ordenes-produccion/nueva?or=1").get_data(as_text=True)
    assert "Transportes ABC" in form and "Patio Norte" in form
    base = {"sede_id": "1", "planta_id": "1", "firma_nombre": "Juan Pérez", "firma_data": PNG,
            "servicio": ["Reencauche", "PAT"], "cant_Reencauche": "1", "cant_PAT": "1",
            "ll_tipo[]": ["Reencauche", "PAT"], "ll_serie[]": ["a100", "a101"],
            "ll_marca[]": ["1", "1"], "ll_medida[]": ["1", "1"], "ll_rin[]": ["1", "1"],
            "ll_banda[]": ["1", "1"], "rz_serie[]": ["a102"], "rz_codigo[]": ["fvu-01"], "rz_obs[]": ["rota"]}
    # Sin elegir servicio: error
    r = c.post("/ordenes-produccion/nueva?or=1", data={**base, "servicio": []})
    assert "Elija el servicio" in r.get_data(as_text=True)
    # Cantidad declarada distinta a las llantas con datos: error
    r = c.post("/ordenes-produccion/nueva?or=1", data={**base, "cant_Reencauche": "3"})
    assert "indicó 3 llanta(s) pero hay 1" in r.get_data(as_text=True)
    # Sin firma ni foto: error
    r = c.post("/ordenes-produccion/nueva?or=1", data={**base, "firma_data": "", "firma_nombre": ""})
    assert "Falta la firma" in r.get_data(as_text=True)
    # Serie repetida: error y se conservan los datos digitados
    r = c.post("/ordenes-produccion/nueva?or=1", data={**base, "ll_serie[]": ["A100", "a100"]})
    html = r.get_data(as_text=True)
    assert "repetida" in html and 'value="A100"' in html
    # Correcta
    r = c.post("/ordenes-produccion/nueva?or=1", data=base, follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "OP-00001" in html and "A100" in html and "Reencauche: 1 · PAT: 1" in html and "FVU-01" in html
    assert re.search(r'img class="firma" src="[^"]+\.png"', html)
    assert c.get("/ordenes-produccion/1/editar").status_code == 403  # solo coordinación edita

    # Foto en lugar de firma
    r = c.post("/ordenes-produccion/nueva?or=1",
               data={**base, "firma_data": "", "firma_nombre": "",
                     "foto": (io.BytesIO(b"\xff\xd8foto"), "hoja.jpg")},
               content_type="multipart/form-data", follow_redirects=True)
    assert "OP-00002" in r.get_data(as_text=True)

    # Movimientos de estado: ingreso a planta (con fecha) y entrega a producción
    from datetime import date
    from app.models import hoy as hoy_col
    hoy = hoy_col().isoformat()
    r = c.post("/ordenes-produccion/1/movimiento", data={"accion": "produccion", "llanta": ["1"]},
               follow_redirects=True)
    assert "No se movieron" in r.get_data(as_text=True)  # primero debe ingresar a planta
    r = c.post("/ordenes-produccion/1/movimiento", data={"accion": "planta", "fecha": "2000-01-01",
                                                          "llanta": ["1", "2"]}, follow_redirects=True)
    assert "entre la fecha de la orden y hoy" in r.get_data(as_text=True)
    r = c.post("/ordenes-produccion/1/movimiento", data={"accion": "planta", "fecha": hoy,
                                                          "llanta": ["1", "2"]}, follow_redirects=True)
    assert "2 llanta(s) pasaron a &#39;Ingresó a planta&#39;" in r.get_data(as_text=True)
    r = c.post("/ordenes-produccion/1/movimiento", data={"accion": "produccion", "llanta": ["1", "2"]},
               follow_redirects=True)
    assert "Ingresó a producción" in r.get_data(as_text=True)

    # D3 Ficha de trabajo por el supervisor (solo la llanta de reencauche queda pendiente)
    entrar(c, "sup@t.com")
    html = c.get("/fichas/").get_data(as_text=True)
    assert "/fichas/nueva/1" in html and "/fichas/nueva/2" not in html
    ficha = {"codigo_producto": "pt-1", "diseno_original_id": "1", "dot": "1223", "serial": "s-001",
             "banda_id": "1", "peso_banda": "8,5", "lote_banda": "L1", "resultado": "Finalizada",
             "mat_1": "1.2", "mat_2": "0,4", "pa_parche[]": ["1", "1"], "pa_cantidad[]": ["2", "1"]}
    r = c.post("/fichas/nueva/1", data=ficha)
    assert "está repetida" in r.get_data(as_text=True) and 'value="8,5"' in r.get_data(as_text=True)
    r = c.post("/fichas/nueva/1", data={**ficha, "resultado": "Rechazada"})
    assert "código FVU" in r.get_data(as_text=True)
    r = c.post("/fichas/nueva/1", data={**ficha, "pa_parche[]": ["1"], "pa_cantidad[]": ["2"]},
               follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "FT-00001" in html and "S-001" in html and "8.500" in html and "230" in html
    assert c.get("/fichas/?formato=xlsx").status_code == 200
    assert "Parche 8" in c.get("/fichas/?formato=csv").get_data(as_text=True)
    assert c.get("/ordenes-produccion/nueva").status_code == 403  # el supervisor no crea OP

    # El cliente solo ve lo suyo y puede descargar
    entrar(c, "cli@t.com")
    assert "OP-00001" in c.get("/ordenes-produccion").get_data(as_text=True)
    html = c.get("/ordenes-produccion/1").get_data(as_text=True)
    assert "Finalizada" in html and "Ingresó a producción" in html and 'name="llanta"' not in html
    r = c.get("/ordenes-produccion?formato=csv")
    assert "A100" in r.get_data(as_text=True)
    assert c.get("/catalogos/").status_code == 403

    # Edición por el administrador conserva llantas existentes
    entrar(c)
    r = c.post("/ordenes-produccion/1/editar",
               data={**base, "firma_data": "", "servicio": ["Reencauche"], "ll_tipo[]": ["Reencauche"],
                     "ll_serie[]": ["A100"], "ll_marca[]": ["1"], "ll_medida[]": ["1"], "ll_rin[]": ["1"],
                     "ll_banda[]": ["1"]},
               follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "A101" in html and "no se puede quitar" in html  # la llanta PAT ya ingresó a producción
    # Una llanta todavía recolectada sí se puede quitar (orden 2)
    r = c.post("/ordenes-produccion/2/editar",
               data={**base, "firma_data": "", "servicio": ["Reencauche"], "ll_tipo[]": ["Reencauche"],
                     "ll_serie[]": ["A100"], "ll_marca[]": ["1"], "ll_medida[]": ["1"], "ll_rin[]": ["1"],
                     "ll_banda[]": ["1"]},
               follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "actualizada" in html and "A101" not in html
    assert c.get("/ordenes-reencauche?formato=xlsx").status_code == 200


def test_propietario_protegido(app):
    c = app.test_client()
    entrar(c)
    r = c.post("/usuarios/nuevo", data={"nombre": "Otro admin", "email": "otro@t.com", "rol": "admin",
                                        "password": "clave12345", "activo": "on"}, follow_redirects=True)
    assert "Usuario guardado" in r.get_data(as_text=True)
    # El propietario no puede quitarse a sí mismo el rol ni desactivarse
    r = c.post("/usuarios/1", data={"nombre": "Yo", "email": "admin@test.com", "rol": "rtc"},
               follow_redirects=True)
    assert "propietario debe seguir activa" in r.get_data(as_text=True)
    # Otro administrador no puede modificar al propietario
    entrar(c, "otro@t.com")
    assert c.get("/usuarios/1").status_code == 403
    assert c.post("/usuarios/1", data={"nombre": "x", "email": "admin@test.com", "rol": "admin",
                                       "activo": "on"}).status_code == 403
    assert c.get("/salud").get_json()["base_de_datos"] == "sqlite"


def _app_railway(monkeypatch, url):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setenv("SECRET_KEY", "x")
    if url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", url)
    from app import create_app
    return create_app().test_client()


def test_railway_sin_base_de_datos(monkeypatch):
    c = _app_railway(monkeypatch, None)
    r = c.get("/salud")
    assert r.status_code == 503 and "Falta la variable DATABASE_URL" in r.get_json()["problemas"][0]
    assert c.get("/login").status_code == 503


@pytest.mark.parametrize("url, texto", [
    ("postgresql://postgres:[clave]@db.abc.supabase.co:5432/postgres", "corchetes"),
    ("postgresql://postgres:cl@ve#1@db.abc.supabase.co:5432/postgres", "mal formada"),
    ("postgresql://postgres:clave123@127.0.0.1:1/postgres", "No se pudo conectar"),
])
def test_railway_url_con_problemas(monkeypatch, url, texto):
    r = _app_railway(monkeypatch, url).get("/salud")
    datos = r.get_json()
    assert r.status_code == 503 and texto in datos["problemas"][0], datos
    assert "clave123" not in str(datos)  # nunca muestra la contraseña


def test_propietario_con_espacios_y_reset(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/p.db")
    monkeypatch.setenv("ADMIN_EMAIL", " Yo@Empresa.com ")
    monkeypatch.setenv("ADMIN_PASSWORD", "primera123 ")
    from app import create_app
    app = create_app()
    app.config["WTF_CSRF_ENABLED"] = False
    assert app.test_client().get("/salud").get_json()["propietario"] == "cuenta creada"
    entrar(app.test_client(), "yo@empresa.com", "primera123")
    # Restablecer la contraseña desde las variables
    monkeypatch.setenv("ADMIN_PASSWORD", "segunda456")
    monkeypatch.setenv("ADMIN_RESET_PASSWORD", "1")
    app = create_app()
    app.config["WTF_CSRF_ENABLED"] = False
    assert "restablecida" in app.test_client().get("/salud").get_json()["propietario"]
    entrar(app.test_client(), "yo@empresa.com", "segunda456")
