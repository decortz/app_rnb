# app_rnb
Aplicativo de gestión de proceso de reencauche Remoboy.

Controla los documentos del proceso desde que el cliente pide el servicio hasta la entrega
(orden de reencauche, orden de producción, ficha de trabajo, factura / rechazo y remisión),
con catálogos cerrados y datos que se heredan de un documento al siguiente.
La hoja de ruta está en `docs/hoja_de_ruta.md`.

Tecnología: Python (Flask), PostgreSQL en Supabase, despliegue en Railway.

## Estado

**Fase 1 (lista):**
- Usuarios y roles (administrador, RTC, cliente, operador y coordinador logístico,
  supervisor de planta, auxiliar administrativo, costos e inventarios).
- Catálogos: clientes (NIT, nombre, dirección, correo y teléfono de contacto) y sus sedes,
  plantas, distribuidores, marcas, medidas, rines, bandas, diseños originales, puestos de
  trabajo, parches, proveedores y materias primas. Los parches (8, 20, 22, 35, 40, 42, 44, 46)
  y las materias primas (caucho, goma, cemento, disolvente, orbicushion) se cargan solos.
- D1 Orden de reencauche (líneas de rin y cantidad).
- D2 Orden de producción: hereda cliente y sede de la D1; primero se elige el servicio
  (Reencauche, PAT o los dos) y la cantidad de cada uno, y luego aparece una fila por llanta.
  Rechazos obvios, firma en pantalla o foto de la hoja firmada y sellada.
  Solo coordinación logística y el administrador la modifican.
- Descarga de todas las listas en CSV y Excel.

**Fase 2 (lista):**
- Estados de cada llanta, que el cliente ve en su orden:
  Recolectada (D2) → Ingresó a planta (el operador registra la fecha) → Ingresó a producción
  (el operador la entrega a industria; queda la fecha y hora) → Finalizada / Rechazada (D3)
  → En proceso de facturación (D4) → En proceso de entrega (D5 / D6).
- D3 Ficha de trabajo, una por llanta de reencauche, la llena el supervisor de planta:
  código de producto terminado, diseño original, DOT, serial interno, banda aplicada
  (avisa si es distinta a la solicitada; el ancho sale del catálogo), peso y lote de banda,
  consumos en kg, parches, resultado y, si es rechazo, código FVU y puesto.
  Si el serial ya tuvo reencauches anteriores, la ficha lo indica (vidas de la llanta).

**Provisional:** los códigos de rechazo (FVU y rechazo obvio) se escriben a mano hasta que
las listas estén en Supabase. El PAT (garantía) se registra en la D2 pero no pasa por ficha
de trabajo: tendrá su propio flujo.

**Siguientes fases:** D7 inventarios y costos (descargue de los consumos de la D3),
D4 / D5 / D6, reportes.

**Base de datos:** al arrancar, la app crea las tablas nuevas y agrega las columnas nuevas a
las tablas existentes. No cambia tipos ni borra columnas.

## Puesta en marcha

### 1. Supabase: crear las tablas
1. Supabase > **SQL Editor** > **New query**.
2. Pegar todo el contenido de [`docs/sql/esquema_supabase.sql`](docs/sql/esquema_supabase.sql) y dar **Run**.
   Crea los catálogos, la tabla de usuarios y los documentos D1 a D6 con sus relaciones,
   activa la seguridad (RLS) y carga parches y materias primas. Se puede volver a correr sin
   borrar ni duplicar nada.
3. **Storage** > **New bucket** > nombre `documentos`, marcado como público (firmas y fotos).

Los catálogos (marcas, medidas, rines, bandas, códigos FVU, rechazo obvio, etc.) se pueden
cargar directo en Supabase con **Table Editor > Insert > Import data from CSV**, o desde la
app en **Catálogos**.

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
