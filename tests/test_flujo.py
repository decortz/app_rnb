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
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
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
    crear(c, "clientes", nit="900123", razon_social="Transportes ABC")
    crear(c, "sedes", cliente_id="1", nombre="Patio Norte", ciudad="Bogotá")
    crear(c, "plantas", nombre="Planta 1", ciudad="Bogotá")
    crear(c, "marcas", nombre="Michelin")
    crear(c, "medidas", nombre="295/80")
    crear(c, "rines", nombre="22.5")
    crear(c, "bandas", marca="Michelin", diseno="XDE", codigo="B-01", ancho="230")
    crear(c, "rechazos", codigo="FVU-01", descripcion="Carcasa rota", uso="patio")
    r = c.post("/catalogos/rines/nuevo", data={"nombre": "22.5", "activo": "on"}, follow_redirects=True)
    assert "Ya existe" in r.get_data(as_text=True)
    assert c.get("/catalogos/parches").get_data(as_text=True).count("<tr") == 9  # 8 parches + encabezado
    assert c.get("/catalogos/bandas?formato=xlsx").status_code == 200

    # Usuarios
    for email, rol, extra in [("rtc@t.com", "rtc", {}), ("op@t.com", "operador_logistico", {}),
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
            "ll_tipo[]": ["Reencauche", "PAT"], "ll_serie[]": ["a100", "a101"],
            "ll_marca[]": ["1", "1"], "ll_medida[]": ["1", "1"], "ll_rin[]": ["1", "1"],
            "ll_banda[]": ["1", "1"], "rz_serie[]": ["a102"], "rz_codigo[]": ["1"], "rz_obs[]": ["rota"]}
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
    assert "OP-00001" in html and "A100" in html and "Reencauche: 1" in html and "FVU-01" in html
    assert re.search(r'img class="firma" src="[^"]+\.png"', html)
    assert c.get("/ordenes-produccion/1/editar").status_code == 403  # solo coordinación edita

    # Foto en lugar de firma
    r = c.post("/ordenes-produccion/nueva?or=1",
               data={**base, "firma_data": "", "firma_nombre": "",
                     "foto": (io.BytesIO(b"\xff\xd8foto"), "hoja.jpg")},
               content_type="multipart/form-data", follow_redirects=True)
    assert "OP-00002" in r.get_data(as_text=True)

    # El cliente solo ve lo suyo y puede descargar
    entrar(c, "cli@t.com")
    assert "OP-00001" in c.get("/ordenes-produccion").get_data(as_text=True)
    r = c.get("/ordenes-produccion?formato=csv")
    assert "A100" in r.get_data(as_text=True)
    assert c.get("/catalogos/").status_code == 403

    # Edición por el administrador conserva llantas existentes
    entrar(c)
    r = c.post("/ordenes-produccion/1/editar",
               data={**base, "firma_data": "", "ll_tipo[]": ["Reencauche"], "ll_serie[]": ["A100"],
                     "ll_marca[]": ["1"], "ll_medida[]": ["1"], "ll_rin[]": ["1"], "ll_banda[]": ["1"]},
               follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "actualizada" in html and "A101" not in html and 'class="firma"' in html
    assert c.get("/ordenes-reencauche?formato=xlsx").status_code == 200
