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

## Variables de entorno

Ver `.env.example`:

| Variable | Qué es |
|---|---|
| `SECRET_KEY` | Clave larga y aleatoria para las sesiones |
| `DATABASE_URL` | Cadena de conexión de Supabase (Project Settings > Database > Connection string > URI, modo *Session pooler*) |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Primer administrador; se crea al arrancar si no existe |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Para guardar firmas y fotos en Supabase Storage |
| `SUPABASE_BUCKET` | Nombre del bucket (por defecto `documentos`) |

Sin las variables de Supabase Storage, las firmas y fotos se guardan en el disco del
servidor, que en Railway se borra en cada despliegue: configúrelas en producción.

## Puesta en marcha

1. **Supabase:** crear el proyecto. En *Storage* crear un bucket **público** llamado
   `documentos`. Las tablas las crea la app sola al arrancar.
2. **Railway:** *New project > Deploy from GitHub repo* > `decortz/app_rnb`, y cargar las
   variables de entorno. Railway usa el `Procfile` para arrancar.
3. Entrar con `ADMIN_EMAIL` / `ADMIN_PASSWORD`, cambiar la contraseña, cargar los catálogos
   y crear los usuarios.

## En local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env        # sin DATABASE_URL usa un archivo SQLite local
python wsgi.py              # http://127.0.0.1:5000
pytest -q                   # prueba del flujo completo
```
