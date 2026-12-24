# app_rnb
Aplicativo de gestión de proceso de reencauche Remoboy.

Controla los documentos del proceso desde que el cliente pide el servicio hasta la entrega
(orden de reencauche, orden de producción, ficha de trabajo, factura / rechazo y remisión),
con catálogos cerrados y datos que se heredan de un documento al siguiente.
La hoja de ruta está en `docs/hoja_de_ruta.md`.

Tecnología: Python (Flask), PostgreSQL en Supabase, despliegue en Railway.

## Estado

**Base de datos (12 tablas):**
- `usuarios` y `clientes` (todos los datos del cliente, la cantidad de sedes y las sedes,
  que se crean junto con el cliente).
- Catálogos fijos:
  - `catalogo_llantas` (marca de la carcasa, diseño original, dimensión / medida, rin)
  - `catalogo_reencauche` (base única: una fila por cada banda que se le puede poner a un producto
    terminado, con su receta; la app solo ofrece las filas en estado `confirmada`)
  - `catalogo_fvu` (código, descripción, categoría)
  - `catalogo_materiales` (materia prima, referencia, proveedor, marca, costo, lote;
    los parches son las filas con materia prima "Parche")
- Documentos: `d1_orden_reencauche`, `d2_orden_produccion` (una fila por llanta, así el
  cliente la busca por serie o por número de orden), `d3_ficha_trabajo` (una por llanta),
  `d4_factura`, `d5_documento_rechazo` y `d6_remision` (sus llantas se guardan dentro del
  documento, copiadas de D2 y D3).
- Plantas: lista fija (Zona Franca (Cota), Tubará (Barranquilla), Duitama, Cali,
  Sabaneta (Medellín)). Se elige en la D1 y la D2 la hereda. Los roles Supervisor de planta,
  Operador logístico y Auxiliar administrativo deben tener una planta asignada y solo ven los
  documentos de esa planta. El rol Cliente es el único que se asigna a un cliente.

**Qué sale de dónde:**
- Marca y medida de la llanta: `catalogo_llantas` (la medida se filtra por marca).
- Diseño original (D3): `catalogo_llantas`, filtrado por la marca de la llanta.
- Rin (D1, D2) y diseño de banda solicitado (D2): `catalogo_reencauche`, según medida y rin.
- Producto terminado, banda, peso y materia prima (D3): `catalogo_reencauche`. El supervisor elige
  marca, diseño, ancho o banda, y cada lista filtra las demás; las cantidades se calculan solas y
  no se pueden digitar. Si la medida no está en el catálogo se ofrecen las del mismo rin, con aviso.
- Códigos de rechazo (D2 rechazo obvio, D3): `catalogo_fvu`.
- Parches (D3): `catalogo_materiales`.

**Estados de cada llanta (los ve el cliente):**
Recolectada (D2) → Ingresó a planta (el operador registra la fecha) → Ingresó a producción
→ Finalizada / Rechazada (D3) → En proceso de facturación (D4) → En proceso de entrega
(D5 / D6) → Entregada (cuando el cliente firma la remisión).
Los rechazos obvios del patio quedan en D2 con el estado "Rechazo obvio".
El PAT (garantía) se registra en la D2 pero no pasa por ficha de trabajo.

**Subir / exportar datos (menú "Datos"):**
- Exportar: se eligen los documentos (D1 a D6) y se filtran por cliente, marca de la carcasa,
  diseño de banda y fechas. Excel con una hoja por documento, o ZIP con un CSV por documento.
  Cada documento abierto tiene además su botón "⬇ CSV" (D4, D5 y D6: una fila por llanta).
- Factura y documento de rechazo: su archivo es el que se sube al ERP. Trae una fila por llanta con
  los datos de todos sus documentos y la materia prima usada. Las columnas se definen en `app/erp.py`.
- Subir por CSV: catálogos (rol Costos e inventarios y administrador) y clientes con sus sedes
  (solo administrador). Cada catálogo tiene su plantilla. Si una fila tiene error, no se guarda
  nada y la app indica qué fila corregir.

**Cambios de datos en una base que ya está en uso:** se corren a mano en Supabase los archivos de
`docs/sql/cambios/`, en orden de fecha. Cada uno dice al comienzo si borra algo.
`esquema_supabase.sql` borra todo, también `catalogo_reencauche`: después hay que volver a cargarlo.

**Siguientes fases:** D7 inventarios y costos, reportes.

## Puesta en marcha

### 1. Supabase: crear las tablas
1. Supabase > **SQL Editor** > **New query**.
2. Pegar todo el contenido de [`docs/sql/esquema_supabase.sql`](docs/sql/esquema_supabase.sql) y dar **Run**.
   **Borra todas las tablas y sus datos, menos `usuarios`**, y crea las 12 tablas con la
   seguridad (RLS) activada. Los usuarios quedan sin cliente asignado.
3. **Storage** > **New bucket** > nombre `documentos`, marcado como público (firmas y fotos).

Los catálogos se cargan desde la app en **Catálogos**, o directo en Supabase con
**Table Editor > Insert > Import data from CSV**.

Si se cambian los modelos de la app, se regenera el SQL con `python scripts/generar_sql.py`.

### 2. Railway: variables del servicio
En el servicio > **Variables**:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Supabase > botón **Connect** > **Session pooler** > URI. Reemplazar `[YOUR-PASSWORD]` por la contraseña de la base de datos. Si la contraseña tiene símbolos (`@ # / ? %`), cámbiela en Supabase por una solo con letras y números. |
| `SECRET_KEY` | Un texto largo y aleatorio (40 caracteres o más) |
| `ADMIN_EMAIL` | El correo del propietario de la app |
| `ADMIN_PASSWORD` | Su contraseña inicial (cámbiela después en la app) |
| `SUPABASE_URL` | Supabase > Project Settings > API > Project URL |
| `SUPABASE_SERVICE_KEY` | Supabase > Project Settings > API > `service_role` (secreta: solo en Railway) |
| `SUPABASE_BUCKET` | `documentos` |
| `TZ` | `America/Bogota` |

Use el **Session pooler** y no la conexión directa: la directa solo funciona por IPv6 y
Railway no la alcanza.

Al guardar las variables, Railway vuelve a desplegar. Para comprobar: abrir
`https://SU-URL.up.railway.app/salud` debe responder `"base_de_datos": "postgresql"`.
Si el despliegue falla, el mensaje de error aparece en **Deployments > View logs**.

### 3. Primer ingreso
Entrar con `ADMIN_EMAIL` / `ADMIN_PASSWORD`. Esa cuenta es la del **propietario**: ningún otro
administrador puede modificarla ni desactivarla. Desde **Usuarios** se crean los demás, con
su rol. Los administradores de la app editan datos desde la app; la base de datos en
Supabase solo la maneja el propietario.

## En local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env        # sin DATABASE_URL usa un archivo SQLite local
python wsgi.py              # http://127.0.0.1:5000
pytest -q                   # prueba del flujo completo
# Contra un PostgreSQL vacío: TEST_DATABASE_URL=postgresql://... pytest -q -k flujo_completo
```
