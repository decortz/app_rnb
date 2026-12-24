"""Prueba del flujo de la Fase 1 con una base SQLite temporal.
Ejecutar: pytest -q
"""
import csv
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


# Producto PT-1 con la banda B-01
BANDA = {"estado": "confirmada", "codigo_producto": "PT-1", "producto_diseno": "XDE",
         "marca": "RECAMIC", "dimension": "295/80R22.5", "rin": "22.5", "tamano": "grande",
         "codigo_banda": "B-01", "banda_diseno": "BR XDE 230", "ancho_banda": "230",
         "peso_banda_kg": "8,5", "cojin_riven_kg": "1,35", "cordon_ralen_kg": "0,18",
         "orbic_rimen_kg": "1,95", "cemento_renit_kg": "0,31"}
DUITAMA = {"planta": "Duitama (Duitama)"}


def entrar(c, email="admin@test.com", pwd="clave12345"):
    c.get("/logout")
    r = c.post("/login", data={"email": email, "password": pwd}, follow_redirects=True)
    assert r.status_code == 200 and "Salir" in r.get_data(as_text=True), "no pudo iniciar sesión"
    if r.request.path == "/cuenta/clave":  # contraseña asignada por el administrador
        c.post("/cuenta/clave", data={"actual": pwd, "nueva": pwd})


def crear(c, clave, **datos):
    r = c.post(f"/catalogos/{clave}/nuevo", data=datos, follow_redirects=True)
    assert "Registro guardado" in r.get_data(as_text=True), r.get_data(as_text=True)[:500]


def estados(app):
    from app.models import D2OrdenProduccion
    with app.app_context():
        return {ll.serie: ll.estado for ll in D2OrdenProduccion.query.all()}


def leer_csv(r):
    return list(csv.DictReader(io.StringIO(r.get_data(as_text=True).lstrip("\ufeff")), delimiter=";"))


def etapa(c, **filtros):
    """{serie: etapa actual} en el buscador de estado de llantas."""
    html = c.get("/estado/", query_string=filtros).get_data(as_text=True)
    salida = {}
    for ficha in html.split('<article class="panel ficha-llanta">')[1:]:
        serie = re.search(r"<h3>Serie (\S+)</h3>", ficha).group(1)
        actual = re.search(r'aria-current="step">.*?<b>(.*?)</b>', ficha, re.S)
        salida[serie] = actual.group(1) if actual else "No recibida"
    return salida


def test_flujo_completo(app):
    c = app.test_client()
    assert c.get("/").status_code == 302  # exige sesión
    entrar(c)

    # Cliente con sus sedes
    r = c.post("/catalogos/clientes/nuevo", data={
        "nit": "900123", "nombre": "Transportes ABC", "correo_contacto": "a@b.co", "activo": "on",
        "sede_nombre[]": ["Patio Norte", "Patio Sur"], "sede_direccion[]": ["Cra 1", "Cra 2"],
        "sede_ciudad[]": ["Bogotá", "Cota"]}, follow_redirects=True)
    assert "Transportes ABC" in r.get_data(as_text=True)
    r = c.post("/catalogos/clientes/nuevo", data={"nit": "1", "nombre": "Sin sedes"},
               follow_redirects=True)
    assert "al menos una sede" in r.get_data(as_text=True)
    assert c.get("/api/sedes/1").get_json() == ["Patio Norte", "Patio Sur"]
    c.post("/catalogos/clientes/nuevo", data={
        "nit": "800999", "nombre": "Otro cliente", "activo": "on", "sede_nombre[]": ["Única"],
        "sede_direccion[]": ["Cl 1"], "sede_ciudad[]": ["Tunja"]})

    # Catálogos estáticos
    crear(c, "llantas", marca="Michelin", diseno="XZE", dimension="295/80", rin="22.5")
    for banda in (BANDA, {**BANDA, "codigo_banda": "B-02", "ancho_banda": "245", "peso_banda_kg": "9,1"},
                  {**BANDA, "codigo_producto": "PT-9", "producto_diseno": "XZY", "codigo_banda": "B-09",
                   "estado": "por_confirmar"},
                  {**BANDA, "codigo_producto": "PT-3", "dimension": "11R22.5", "producto_diseno": "XZE"}):
        crear(c, "reencauche", **banda)
    r = c.post("/catalogos/reencauche/nuevo", data=BANDA)
    assert "Ya existe" in r.get_data(as_text=True)
    r = c.post("/catalogos/reencauche/nuevo", data={**BANDA, "codigo_banda": ""})
    assert "Una combinación confirmada necesita codigo_banda" in r.get_data(as_text=True)
    crear(c, "fvu", codigo="r01", descripcion="Carcasa dañada", categoria="Carcasa")
    crear(c, "materiales", materia_prima="Parche", referencia="P-20", proveedor="Prov",
          marca="Rema", costo="1500,50", lote="L1")
    assert "R01" in c.get("/catalogos/fvu").get_data(as_text=True)
    assert c.get("/catalogos/reencauche?formato=xlsx").status_code == 200

    # Usuarios
    for email, rol, extra in [("rtc@t.com", "rtc", {}), ("op@t.com", "operador_logistico", DUITAMA),
                              ("sup@t.com", "supervisor_planta", DUITAMA),
                              ("aux@t.com", "auxiliar_administrativo", DUITAMA),
                              ("coord@t.com", "coordinador_logistico", {}),
                              ("cli@t.com", "cliente", {"cliente_id": "1"}),
                              ("cli2@t.com", "cliente", {"cliente_id": "2"})]:
        r = c.post("/usuarios/nuevo", data={"nombre": rol, "email": email, "rol": rol,
                                            "password": "clave12345", "activo": "on", **extra},
                   follow_redirects=True)
        assert "Usuario guardado" in r.get_data(as_text=True)

    # D1 por el RTC
    entrar(c, "rtc@t.com")
    r = c.post("/d1/nueva", data={"cliente_id": "1", "sede": "Patio Norte", **DUITAMA,
                                  "item_rin[]": ["22.5"], "item_cantidad[]": ["3"]},
               follow_redirects=True)
    assert "OR-00001" in r.get_data(as_text=True)
    r = c.post("/d1/nueva", data={"cliente_id": "1", "sede": "Otra",
                                  "item_rin[]": ["17"], "item_cantidad[]": ["1"]})
    assert "no corresponde" in r.get_data(as_text=True)
    assert "Seleccione la planta" in r.get_data(as_text=True)

    # D2 por el operador logístico: 2 llantas + 1 rechazo obvio
    entrar(c, "op@t.com")
    base = {"sede": "Patio Norte", "planta": "Cali (Cali)",  # se ignora: la planta sale de la D1
            "servicio": ["Reencauche", "PAT"], "cant_reencauche": "2", "cant_pat": "1",
            "ll_tipo[]": ["Reencauche", "Reencauche", "PAT"], "ll_serie[]": ["a100", "A200", "p1"],
            "ll_marca[]": ["Michelin"] * 3, "ll_medida[]": ["295/80"] * 3,
            "ll_diseno[]": ["XZE"] * 3, "ll_rin[]": ["22.5"] * 3, "ll_banda[]": ["RECAMIC|XDE"] * 2 + [""],
            "rz_serie[]": ["x9"], "rz_codigo[]": ["R01"], "rz_obs[]": ["Corte"],
            "firma_nombre": "Juan", "firma_data": PNG}
    for malo, texto in [({"cant_reencauche": "3"}, "indicó 3"),
                        ({"ll_serie[]": ["A1", "a1", "P1"]}, "repetida"),
                        ({"ll_medida[]": ["11R22.5"] * 3}, "marca y medida"),
                        ({"ll_diseno[]": ["", "XZE", "XZE"]}, "diseño original"),
                        ({"ll_banda[]": ["", "RECAMIC|XDE", ""]}, "elija una banda"),
                        ({"ll_banda[]": ["RECAMIC|XZE", "RECAMIC|XDE", ""]}, "elija una banda"),  # otra medida
                        ({"ll_banda[]": ["RECAMIC|XZY", "RECAMIC|XDE", ""]}, "elija una banda"),
                        ({"firma_data": "", "foto": (io.BytesIO(b""), "")}, "firma")]:
        r = c.post("/d2/nueva?d1=1", data={**base, **malo})
        assert texto in r.get_data(as_text=True), texto
    r = c.post("/d2/nueva?d1=1", data=base, follow_redirects=True)
    assert "OP-00001" in r.get_data(as_text=True)
    assert estados(app) == {"A100": "Recolectada", "A200": "Recolectada", "P1": "Recolectada",
                            "X9": "Rechazo obvio"}
    with app.app_context():
        from app.models import D2OrdenProduccion
        assert {x.planta for x in D2OrdenProduccion.query} == {"Duitama (Duitama)"}
        pat = D2OrdenProduccion.query.filter_by(serie="P1").one()
        assert (pat.tipo_servicio, pat.diseno_solicitado, pat.banda_solicitada, pat.diseno_original) == \
            ("PAT", None, None, "XZE")

    # Estado de llantas: recién recogidas
    assert etapa(c, op="OP-00001") == {"A100": "En recolección", "A200": "En recolección",
                                       "P1": "En recolección", "X9": "No recibida"}
    assert etapa(c, **{"or": "1"}).keys() == {"A100", "A200", "P1", "X9"}
    assert etapa(c, serie="a2") == {"A200": "En recolección"}
    assert "debe ser un número" in c.get("/estado/?op=abc").get_data(as_text=True)

    # Movimientos
    hoy = __import__("app.models", fromlist=["hoy"]).hoy().isoformat()
    c.post("/d2/1/movimiento", data={"accion": "planta", "fecha": hoy, "llanta": ["1", "2", "3"]})
    c.post("/d2/1/movimiento", data={"accion": "produccion", "llanta": ["1", "2", "3"]})
    assert estados(app)["A200"] == "Ingresó a producción"
    assert etapa(c, serie="A200") == {"A200": "Ingresó a producción"}

    # El cliente busca su llanta por serie y por número de orden
    entrar(c, "cli@t.com")
    assert "A200" not in c.get("/d2").get_data(as_text=True)  # no carga nada sin buscar
    assert "A200" in c.get("/d2?texto=a200").get_data(as_text=True)
    assert "A100" in c.get("/d2?texto=OP-00001").get_data(as_text=True)
    assert etapa(c, serie="A100") == {"A100": "Ingresó a producción"}
    entrar(c, "cli2@t.com")  # otro cliente no ve llantas ajenas
    assert etapa(c, serie="A100") == {} and etapa(c, op="1") == {}

    # D3 por el supervisor: una finalizada y una rechazada
    entrar(c, "sup@t.com")
    assert "A100" in c.get("/d3/").get_data(as_text=True)
    ficha = {"codigo_producto": "PT-1", "dot": "1234", "serial": "s1",
             "codigo_banda": "B-01", "peso_banda": "99", "cojin_riven_kg": "99",  # se ignoran
             "resultado": "Finalizada",
             "pa_referencia[]": ["P-20"], "pa_cantidad[]": ["2"]}
    assert "P1" not in c.get("/d3/").get_data(as_text=True)  # el PAT no lleva ficha
    r = c.post("/d3/nueva/1", data={**ficha, "resultado": ""})
    assert "estado final" in r.get_data(as_text=True)
    html = c.get("/d3/nueva/1").get_data(as_text=True)
    assert "B-02" in html and "B-09" not in html and "PT-3" not in html  # confirmadas y de su medida
    for malo, texto in [({"codigo_banda": ""}, "Elija el producto terminado"),
                        ({"codigo_banda": "B-09"}, "no se puede aplicar"),
                        ({"codigo_producto": "PT-3"}, "no se puede aplicar"),
                        ({"resultado": "Rechazada", "codigo_fvu": "R01", "con_banda": "1",
                          "codigo_banda": ""}, "Elija el producto terminado")]:
        assert texto in c.post("/d3/nueva/1", data={**ficha, **malo}).get_data(as_text=True), malo
    r = c.post("/d3/nueva/1", data=ficha, follow_redirects=True)
    assert "FT-00001" in r.get_data(as_text=True)
    r = c.post("/d3/nueva/2", data={**ficha, "resultado": "Rechazada", "codigo_fvu": "R01"},
               follow_redirects=True)
    assert "FT-00002" in r.get_data(as_text=True)
    with app.app_context():
        from app.models import D3FichaTrabajo
        from app import db
        f1 = db.session.get(D3FichaTrabajo, 1)
        assert [float(x) for x in (f1.peso_banda, f1.cojin_riven_kg, f1.cordon_ralen_kg,
                                   f1.orbic_rimen_kg, f1.cemento_renit_kg)] == [8.5, 1.35, 0.18, 1.95, 0.31]
        assert (f1.producto_marca, f1.producto_diseno, f1.ancho_banda) == ("RECAMIC", "XDE", "230")
        # Rechazada sin banda: queda el producto solicitado, pero no gasta materia prima
        f2 = db.session.get(D3FichaTrabajo, 2)
        assert (f2.codigo_producto, f2.banda_codigo, f2.peso_banda, f2.cojin_riven_kg) == \
            ("PT-1", None, None, None)
        assert (f1.serie, f1.banda_codigo, f1.diseno_original, f1.parches) == \
            ("A100", "B-01", "XZE", [{"referencia": "P-20", "cantidad": 2}])
    assert etapa(c, serial="s1") == {"A100": "Finalizada", "A200": "Rechazada"}
    # Si el catálogo cambia, corregir la ficha no cambia lo que ya se gastó
    with app.app_context():
        from app.models import CatalogoReencauche
        CatalogoReencauche.query.filter_by(codigo_banda="B-01").update({"peso_banda_kg": 20,
                                                                        "estado": "retirada"})
        db.session.commit()
    c.post("/d3/1/editar", data={**ficha, "dot": "5678"})
    with app.app_context():
        f1 = db.session.get(D3FichaTrabajo, 1)
        assert (f1.dot, float(f1.peso_banda), f1.banda_codigo) == ("5678", 8.5, "B-01")

    # D4 factura y D5 rechazo por el auxiliar administrativo
    entrar(c, "aux@t.com")
    r = c.post("/d4/nuevo?op=1", data={"numero_factura": "fe-10", "fecha_factura": hoy,
                                       "llanta": ["1"], "precio_1": "350000"}, follow_redirects=True)
    assert "FA-00001" in r.get_data(as_text=True)
    r = c.post("/d4/nuevo?op=1", data={"numero_factura": "FE-10", "fecha_factura": hoy,
                                       "llanta": ["1"]})
    assert "Marque al menos" in r.get_data(as_text=True)  # ya no está pendiente
    r = c.post("/d5/nuevo?op=1", data={"llanta": ["2"]}, follow_redirects=True)
    assert "DR-00001" in r.get_data(as_text=True)
    assert estados(app)["A100"] == "En proceso de facturación"
    assert etapa(c, op="1") == {"A100": "Facturada", "A200": "Documento de rechazo",
                                "P1": "Ingresó a producción", "X9": "No recibida"}

    # D6 remisión por el coordinador y entrega firmada
    entrar(c, "coord@t.com")
    r = c.post("/d6/nuevo?op=1", data={"llanta": ["1", "2"]}, follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "RM-00001" in html and "FE-10" in html
    assert etapa(c, serie="A100") == {"A100": "En camino a tu vehículo"}  # remisión sin firmar
    r = c.post("/d6/1/entregar", data={"firma_nombre": "Ana", "firma_data": PNG},
               follow_redirects=True)
    assert "Entrega registrada" in r.get_data(as_text=True)
    assert estados(app) == {"A100": "Entregada", "A200": "Entregada", "P1": "Ingresó a producción",
                            "X9": "Rechazo obvio"}
    assert etapa(c, serie="A100") == {"A100": "Entregada"}
    assert "Entregada el " in c.get("/estado/?serie=A100").get_data(as_text=True)

    # Listados y exportaciones
    entrar(c)
    r = c.get("/d4/1?formato=csv")
    fila, = leer_csv(r)
    esperado = {"tipo_documento": "Factura", "numero_factura": "FE-10", "precio_llanta": "350000",
                "cliente_nit": "900123", "orden_reencauche": "OR-00001", "or_llantas_por_rin": "3 x 22.5",
                "orden_produccion": "OP-00001", "planta": "Duitama (Duitama)", "serie": "A100",
                "marca_carcasa": "Michelin", "ficha_trabajo": "FT-00001", "codigo_producto": "PT-1",
                "dot": "5678", "resultado": "Finalizada", "remision": "RM-00001", "recibido_por": "Ana",
                "banda_codigo": "B-01", "banda_diseno": "BR XDE 230", "producto_diseno": "XDE",
                "banda_ancho": "230",
                "parche_P-20": "2"}
    assert {k: fila[k] for k in esperado} == esperado
    assert float(fila["cojin_riven_kg"].replace(",", ".")) == 1.35
    assert float(fila["banda_kg"].replace(",", ".")) == 8.5 and "." not in fila["banda_kg"]
    rechazo, = leer_csv(c.get("/d5/1?formato=csv"))
    assert (rechazo["tipo_documento"], rechazo["codigo_fvu"], rechazo["descripcion_fvu"],
            rechazo["serie"], rechazo["precio_llanta"]) == \
        ("Documento de rechazo", "R01", "Carcasa dañada", "A200", "")
    assert list(rechazo) == list(fila)  # mismas columnas en los dos documentos
    xlsx = c.get("/d4/1?formato=xlsx")
    assert xlsx.status_code == 200 and xlsx.data[:2] == b"PK"
    assert "A200" in c.get("/d2/1?formato=csv").get_data(as_text=True)
    assert c.get("/d1/1?formato=xlsx").status_code == 200
    # Varios documentos: Excel con una hoja por documento; CSV en un ZIP
    import zipfile
    from openpyxl import load_workbook
    r = c.post("/datos/exportar", data={"doc": ["d2", "d4", "d6"], "formato": "xlsx",
                                        "marca": "Michelin"})
    libro = load_workbook(io.BytesIO(r.data))
    assert libro.sheetnames == ["d2_orden_produccion", "d4_factura", "d6_remision"]
    assert libro["d4_factura"].max_row == 2  # encabezado + FE-10
    r = c.post("/datos/exportar", data={"doc": ["d1", "d3"], "formato": "csv"})
    assert len(zipfile.ZipFile(io.BytesIO(r.data)).namelist()) == 2
    r = c.post("/datos/exportar", data={"doc": ["d2"], "formato": "csv", "diseno_banda": "OTRO"})
    assert r.get_data(as_text=True).count("\n") <= 1  # ninguna llanta con ese diseño
    r = c.post("/datos/exportar", data={"doc": ["d3"], "formato": "csv", "diseno_banda": "XDE"})
    assert "A100" in r.get_data(as_text=True)
    r = c.get("/d4/?cliente=1&formato=csv")
    assert r.status_code == 200 and "FE-10" in r.get_data(as_text=True)
    assert "FT-00001" in c.get("/d3/?banda=XDE").get_data(as_text=True)
    assert "RM-00001" in c.get(f"/d6/?desde={hoy}&hasta={hoy}").get_data(as_text=True)
    assert "FT-00001" not in c.get("/d3/?banda=XZE").get_data(as_text=True)
    assert "FA-00001" in c.get("/d4/?banda=XDE").get_data(as_text=True)
    assert "A100" in c.get("/d2?banda=XDE").get_data(as_text=True)
    for url in ["/d1", "/d2", "/d3/", "/d4/", "/d5/", "/d6/", "/d1?texto=OR-1", "/d2?formato=xlsx",
                "/d2/1", "/d1/1", "/d3/1", "/estado/", "/d4/1", "/d5/1", "/d6/1", "/catalogos/", "/usuarios", "/"]:
        assert c.get(url).status_code == 200, url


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


def test_recuperar_clave(app):
    c = app.test_client()
    entrar(c)
    c.post("/usuarios/nuevo", data={"nombre": "Ana", "email": "ana@t.com", "rol": "rtc",
                                    "password": "clave12345", "activo": "on"})
    c.get("/logout")
    # Mismo mensaje exista o no el correo
    for correo in ("ana@t.com", "nadie@t.com"):
        r = c.post("/recuperar", data={"email": correo})
        assert "Su cambio de contraseña fue enviado, contacte al administrador" in r.get_data(as_text=True)
    entrar(c)
    html = c.get("/usuarios").get_data(as_text=True)
    assert "Solicitudes de cambio de contraseña" in html and "ana@t.com" in html
    assert "solicitud(es) de cambio" in c.get("/").get_data(as_text=True)
    c.post("/usuarios/2", data={"nombre": "Ana", "email": "ana@t.com", "rol": "rtc",
                                "password": "temporal123", "activo": "on"})
    assert "Solicitudes de cambio" not in c.get("/usuarios").get_data(as_text=True)
    # Con la contraseña temporal, la app obliga a cambiarla
    c.get("/logout")
    c.post("/login", data={"email": "ana@t.com", "password": "temporal123"})
    r = c.get("/d1")
    assert r.status_code == 302 and "/cuenta/clave" in r.headers["Location"]
    c.post("/cuenta/clave", data={"actual": "temporal123", "nueva": "nueva12345"})
    assert c.get("/d1").status_code == 200


def subir(c, catalogo, texto):
    return c.post("/datos/subir", data={"catalogo": catalogo,
                                        "archivo": (io.BytesIO(texto.encode("utf-8")), "datos.csv")},
                  content_type="multipart/form-data", follow_redirects=True).get_data(as_text=True)


def csv_bandas(*filas):
    """Las 8 primeras columnas de cada fila; las demás van vacías."""
    from app.catalogos import CATALOGOS
    columnas = list(CATALOGOS["reencauche"][2])
    return "\n".join([";".join(columnas)] + [f + ";" * (len(columnas) - 8) for f in filas]) + "\n"


def test_clave_medida():
    from app.reencauche import clave_medida
    for medida, rin, clave in [("295/80", "22.5", "295/80R22.5"), ("295/80R22.5", "22.5", "295/80R22.5"),
                               ("295/80 R 22,5", "22.5", "295/80R22.5"), ("12", "22.5", "12R22.5"),
                               ("12.00-20", "20", "12R20"), ("1200", "20", "12R20"),
                               ("9.5R17.5", "17.5", "9.5R17.5"), ("11R22.5", None, "11R22.5"),
                               ("abc", "22.5", None), (None, None, None)]:
        assert clave_medida(medida, rin) == clave, medida


def test_subir_catalogos_csv(app):
    c = app.test_client()
    entrar(c)
    assert "marca;diseno;dimension;rin" in c.get("/datos/plantilla/llantas").get_data(as_text=True)
    html = subir(c, "llantas", "\ufeffmarca;diseno;dimension;rin\nMichelin;XZE;295/80;22.5\n"
                               "Goodyear;G665;275/80;22.5\n")
    assert "2 nuevo(s)" in html
    assert "omitido(s)" in subir(c, "llantas", "marca;diseno;dimension;rin\nMichelin;XZE;295/80;22.5\n")
    # Con un error no se guarda nada
    html = subir(c, "llantas", "marca;diseno;dimension;rin\nPirelli;A;1;1\n;sin marca;2;2\n")
    assert "No se guardó nada" in html and "Fila 3" in html
    assert "Pirelli" not in c.get("/catalogos/llantas").get_data(as_text=True)
    assert "faltan las columnas" in subir(c, "reencauche", "marca;diseno\nX;Y\n")
    # FVU: agrega y actualiza por código; separador coma también sirve
    subir(c, "fvu", "codigo,descripcion,categoria\nr01,Corte,Carcasa\n")
    assert "1 actualizado(s)" in subir(c, "fvu", "codigo,descripcion,categoria\nR01,Corte lateral,Carcasa\n")
    assert "Corte lateral" in c.get("/catalogos/fvu").get_data(as_text=True)
    assert "número" in subir(c, "materiales", "materia_prima;referencia;proveedor;marca;costo;lote\n"
                                              "Parche;20;P;M;abc;L1\n")
    # Clientes: una fila por sede, mismo NIT = mismo cliente
    html = subir(c, "clientes", "nit;nombre;direccion;ciudad;correo_contacto;telefono_contacto;"
                                "sede_nombre;sede_direccion;sede_ciudad\n"
                                "900;Transportes ABC;;Bogotá;;;Patio Norte;Cra 1;Bogotá\n"
                                "900;Transportes ABC;;Bogotá;;;Patio Sur;Cra 2;Cota\n")
    assert "1 nuevo(s)" in html
    assert c.get("/api/sedes/1").get_json() == ["Patio Norte", "Patio Sur"]

    # Costos e inventarios sube catálogos pero no clientes; otros roles no suben nada
    for email, rol in [("inv@t.com", "compras_inventarios"), ("rtc@t.com", "rtc")]:
        c.post("/usuarios/nuevo", data={"nombre": rol, "email": email, "rol": rol,
                                        "password": "clave12345", "activo": "on"})
    entrar(c, "inv@t.com")
    assert "1 nuevo(s)" in subir(c, "reencauche", csv_bandas("confirmada;P1;XDE;M;295/80R22.5;22.5;;B1"))
    html = subir(c, "reencauche", csv_bandas("confirmada;P1;XDE;M;295/80R22.5;22.5;;B1",
                                             "sin_banda;P2;XZE;M;11R22.5;22.5;;"))
    assert "1 nuevo(s)" in html and "1 actualizado(s)" in html
    html = subir(c, "reencauche", csv_bandas("otro;P3;;;;;;B1", "confirmada;P4;XDE;M;;22.5;;B1"))
    assert "Fila 2: 'estado' debe ser" in html.replace("&#39;", "'") and "Fila 3: una combinación" in html
    assert c.post("/datos/subir", data={"catalogo": "clientes"}).status_code == 403
    # También edita llantas y bandas una por una; FVU y clientes siguen siendo del administrador
    crear(c, "llantas", marca="Bridgestone", diseno="R268", dimension="295/80", rin="22.5")
    assert c.get("/catalogos/reencauche/nuevo").status_code == 200
    assert c.get("/catalogos/fvu/nuevo").status_code == 403
    assert c.get("/catalogos/clientes/nuevo").status_code == 403
    entrar(c, "rtc@t.com")
    assert c.post("/datos/subir", data={"catalogo": "llantas"}).status_code == 403
    assert "Subir catálogos" not in c.get("/datos/").get_data(as_text=True)


def nuevo_usuario(c, email, rol, **extra):
    return c.post("/usuarios/nuevo", data={"nombre": email.split("@")[0], "email": email, "rol": rol,
                                           "password": "clave12345", "activo": "on", **extra},
                  follow_redirects=True).get_data(as_text=True)


def test_documentos_por_planta(app):
    """Los roles de planta exigen planta y solo ven lo suyo, en todos los documentos."""
    from app import db
    from app.models import (PLANTAS, Cliente, D1OrdenReencauche, D2OrdenProduccion, D3FichaTrabajo,
                            D4Factura, D5DocumentoRechazo, D6Remision, Usuario, hoy)
    assert "Sabaneta (Medellín)" in PLANTAS and "Medellín (Medellín)" not in PLANTAS
    c = app.test_client()
    entrar(c)
    with app.app_context():
        db.session.add(Cliente(id=1, nit="1", nombre="ABC", sedes=[{"nombre": "Patio"}]))
        db.session.commit()
    for rol in ("operador_logistico", "supervisor_planta", "auxiliar_administrativo"):
        assert "debe estar asignado a una planta" in nuevo_usuario(c, "x@t.com", rol)
        assert "Usuario guardado" in nuevo_usuario(c, f"{rol}@t.com", rol, planta="Cali (Cali)",
                                                   cliente_id="1")
    nuevo_usuario(c, "coord@t.com", "coordinador_logistico", planta="Cali (Cali)", cliente_id="1")
    nuevo_usuario(c, "cli@t.com", "cliente", planta="Cali (Cali)", cliente_id="1")
    with app.app_context():
        datos = {u.rol: (u.planta, u.cliente_id) for u in Usuario.query}
        assert datos["supervisor_planta"] == ("Cali (Cali)", None)
        assert datos["coordinador_logistico"] == (None, None)
        assert datos["cliente"] == (None, 1)

        # Orden 1 en Cali, orden 2 en Duitama, y la 3 es vieja: sin planta ni orden de producción
        for n, planta in ((1, "Cali (Cali)"), (2, "Duitama (Duitama)"), (3, None)):
            db.session.add(D1OrdenReencauche(id=n, rtc_id=1, cliente_id=1, sede="Patio", planta=planta,
                                             cantidad_llantas=1, llantas_por_rin=[]))
            db.session.flush()
            if not planta:
                continue
            for k, estado in enumerate(("Finalizada", "Ingresó a producción")):
                i = n * 10 + k
                db.session.add(D2OrdenProduccion(
                    id=i, numero_op=n, d1_id=n, cliente_id=1, sede="Patio", planta=planta, operador_id=1,
                    serie=f"S{i}", tipo_servicio="Reencauche", estado=estado))
            db.session.flush()
            db.session.add(D3FichaTrabajo(id=n, d2_id=n * 10, numero_op=n, cliente_id=1, serie=f"S{n}0",
                                          codigo_producto="P", dot="1", serial="1",
                                          resultado="Finalizada", supervisor_id=1))
            comun = dict(id=n, numero_op=n, cliente_id=1, creado_por_id=1,
                         llantas=[{"d2_id": n * 10, "d3_id": n, "serie": f"S{n}0"}])
            db.session.add(D4Factura(**comun, numero_factura=f"FE-{n}", fecha_factura=hoy()))
            db.session.add(D5DocumentoRechazo(**comun))
            db.session.add(D6Remision(**comun))
        db.session.commit()

    propias = {"operador_logistico": ["/d1/1", "/d2/1", "/d3/1", "/d4/1", "/d5/1", "/d6/1"],
               "supervisor_planta": ["/d2/1", "/d3/1", "/d3/nueva/11"],
               "auxiliar_administrativo": ["/d2/1", "/d3/1", "/d4/1", "/d5/1", "/d6/1", "/d4/nuevo?op=1"]}
    for rol, urls in propias.items():
        entrar(c, f"{rol}@t.com")
        for url in urls:
            ajena = url.replace("11", "21") if "11" in url else url.replace("1", "2")
            assert c.get(url).status_code == 200, (rol, url)
            assert c.get(ajena).status_code == 403, (rol, ajena)
        assert c.get("/").status_code == 200
        assert "S10" in etapa(c, serie="S") and "S20" not in etapa(c, serie="S")
        dia = hoy().isoformat()
        for url in ("/d2", "/d3/"):
            html = c.get(f"{url}?desde={dia}&formato=csv").get_data(as_text=True)
            assert "S10" in html and "S20" not in html, (rol, url)
        r = c.post("/datos/exportar", data={"doc": ["d2"], "formato": "csv"})
        assert {f["planta"] for f in leer_csv(r)} == {"Cali (Cali)"}
    # Colas de pendientes y listados de factura, rechazo y remisión (auxiliar administrativo)
    for t in ("d4", "d5", "d6"):
        html = c.get(f"/{t}/?cliente=1").get_data(as_text=True)
        assert "OP-00001" in html and "OP-00002" not in html, t
        assert {f["serie" if t != "d6" else "llantas"].count("S20")
                for f in leer_csv(c.get(f"/{t}/?cliente=1&formato=csv"))} == {0}
    entrar(c, "operador_logistico@t.com")
    assert c.get("/d2/nueva?d1=2").status_code == 403
    assert c.post("/d6/2/entregar").status_code == 403
    assert c.post("/d2/2/movimiento").status_code == 403
    assert "OR-00003" not in c.get("/d2").get_data(as_text=True)

    # La orden vieja sin planta la asigna el coordinador; con llantas en planta ya no se cambia
    assert c.post("/d1/3/planta", data={"planta": "Cali (Cali)"}).status_code == 403
    entrar(c, "coord@t.com")
    assert "Asignar la planta" in c.get("/d1/3").get_data(as_text=True)
    c.post("/d1/3/planta", data={"planta": "Cali (Cali)"})
    r = c.post("/d1/1/planta", data={"planta": "Duitama (Duitama)"}, follow_redirects=True)
    assert "No se puede cambiar" in r.get_data(as_text=True)
    entrar(c, "operador_logistico@t.com")
    assert "OR-00003" in c.get("/d2").get_data(as_text=True)

    # Un usuario anterior al cambio, sin planta: no ve nada y la app avisa
    with app.app_context():
        Usuario.query.filter_by(rol="operador_logistico").one().planta = None
        db.session.commit()
    assert "no tiene planta asignada" in c.get("/").get_data(as_text=True)
    assert c.get("/d2/1").status_code == 403 and etapa(c, serie="S") == {}
    entrar(c)
    assert "sin planta asignada" in c.get("/").get_data(as_text=True)
    assert "Sin planta asignada" in c.get("/usuarios").get_data(as_text=True)
