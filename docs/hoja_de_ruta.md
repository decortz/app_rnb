HOJA DE RUTA - APP DE CONTROL DE DOCUMENTOS Y PROCESOS DE REENCAUCHE
Versión 0.1 - borrador para completar

======================================================================
1. OBJETIVO
======================================================================
Controlar desde un dispositivo en cada puesto de trabajo el ciclo completo
de la llanta del cliente, desde la solicitud hasta la entrega, para:
- Evitar errores de llenado y digitación (catálogos cerrados y datos que
  se copian automáticamente de un documento al siguiente).
- Controlar el consumo real de materias primas (banda, caucho, goma,
  cemento, parches) por llanta, y con eso inventarios y costos.
- Dejar trazabilidad para Michelin, ISO 9001, ISO 14001 y la norma técnica
  colombiana de llantas.
- Permitir a los clientes visualizar el avance real de sus llantas para que 
  sepan en qué parte del proceso van y posible fecha de entrega.

======================================================================
2. TECNOLOGÍA
======================================================================
- Lenguaje: Python (framework web por confirmar, ej. FastAPI o Flask)
- Código: repositorio en GitHub
- Despliegue: Railway
- Base de datos y archivos (firmas, fotos): Supabase
- Uso desde computador / celular / tablet en oficina, patio y en planta

======================================================================
3. CONVENCIÓN PARA MARCAR LOS CAMPOS
======================================================================
Al completar cada lista, marca cada campo con una de estas etiquetas:

[BD]      Lista cerrada desde base de datos (el usuario solo elige).
[HEREDA]  Se copia exacto de un documento anterior (no se puede editar,
          o solo se edita con permiso). Indicar de qué documento viene.
[MANUAL]  Lo digita el usuario (texto, número, fecha).
[AUTO]    Lo genera o calcula la app (consecutivo, fecha/hora, usuario,
          totales, costos).
[FIRMA]   Firma en pantalla o foto del documento físico firmado/sellado.
[FOTO]    Foto adjunta (evidencia).

======================================================================
4. FLUJO GENERAL
======================================================================
  -> D1 Orden de reencauche (Comercial)
  -> D2 Orden de producción (Logística)
       -> Recolección en patio del cliente + rechazos obvios
  -> D3 Ficha de trabajo por llanta (Industria, puesto por puesto)
       -> resultado: LLANTA TERMINADA o RECHAZO (código FVU)
  -> D4 Factura  y/o  D5 Documento de rechazo (Administrativa y financiera)
  -> D6 Remisión (Logística)

Transversal: D7 Base de datos de materia prima disponible (Costos e inventarios)
       -> Entradas de materia prima y descargue automático por consumo en la ficha de trabajo.

======================================================================
5. DOCUMENTOS (completar los campos)
======================================================================

----------------------------------------------------------------------
D1. ORDEN DE REENCAUCHE
----------------------------------------------------------------------
Proceso que controla: Comercial
Quién la llena: RTC (Responsable Técnico / Comercial o Cliente)
Campos:
- Consecutivo de la orden ................  [AUTO]
- Fecha ................................... [AUTO]
- RTC ..................................... [AUTO] (usuario conectado)
- Cantidad de llantas ..................... [MANUAL] (número int)
- Tamaño de cada llanta (rin) ............. [BD] (solo rines de la base de datos de llantas) 

----------------------------------------------------------------------
D2. ORDEN DE PRODUCCIÓN
----------------------------------------------------------------------
Proceso que controla: Logística (coordinación logística tiene acceso total)
Quién la llena: Operador logístico en el patio del cliente
Quién la firma: Cliente (firma en celular o foto del documento físico
con firma y sello)
Campos:
- Consecutivo ............................. [AUTO]
- Fecha ................................... [AUTO]
- N° orden de reencauche .................. [HEREDA D1]
- Cliente ................................. [HEREDA D1]
- Planta / ciudad ......................... [BD]
- Distribuidor ............................ [BD] (no obligatorio)
- Cliente (NIT, razón social) ............. [BD] (se crean clientes por administrador)
- Sede / patio de recolección ............. [BD] (se crean sedes para cada cliente)
- Tipo de servicio ........................ [BD] (Opciones: Reencauche ó PAT - Pedido de Asistencia Técnica o garantía)
- Cantidad de llantas ..................... [MANUAL] (por servicio se debe elegir la cantidad)
- Por cada llanta recibida:
    - Serie / número de la llanta ......... [MANUAL]
    - Marca de la carcasa ................. [BD]
    - Medida (ancho / alto) ............... [BD]
    - Rin ................................. [BD]
    - Diseño de banda solicitado .......... [BD]
- Llantas no recibidas (rechazo obvio) .... [BD] (códigos FVU)
- Observaciones ........................... [MANUAL]
- Firma del cliente ....................... [FIRMA] (nombre responsable del cliente)
- Foto de la hoja firmada ................. [IMAGEN] (en caso de que el cliente solicite firma con sello físico)

----------------------------------------------------------------------
D3. FICHA DE TRABAJO (una por llanta)
----------------------------------------------------------------------
Proceso que controla: Industria (planta)
Quién la llena: Supervisor de planta que entrega la llanta a logística para entrega
Campos:
- N° ficha ................................ [AUTO]
- Fecha inicio de producción .............. [AUTO] (debe existir un punto donde logístico entregue a técnico y marque la fecha automático, el documento se llena al finalizar la producción)
- N° orden de producción, cliente ......... [HEREDA D2]
- Serie, marca, medida, rin, diseño de banda ... [HEREDA D2]
- Código producto terminado solicitado .... [MANUAL]
- Diseño original de la llanta ............ [BD]
- DOT ..................................... [MANUAL]
- Serial .................................. [MANUAL] (lo debe llenar del consecutivo interno que lleva industria)
Consumos (descargan inventario):
  - Código de la banda ...................... [BD]
  - Ancho de la banda ....................... [AUTO] (lo saca del código de la banda)
  - Peso de la banda ........................ [MANUAL] (medida en kilos)
  - Referencia y lote de banda .............. [BD]
  - Caucho (cantidad) ....................... [BD] (solo pide medida en kilos)
  - Goma (cantidad) ......................... [BD] (solo pide medida en kilos)
  - Cemento (cantidad) ...................... [BD] (solo pide medida en kilos)
  - Disolvente .............................. [BD] (solo pide medida en kilos)
  - Parches (referencia y cantidad) ......... [BD] + [MANUAL] (número int)
- Estado: LLANTA TERMINADA / RECHAZO ...... [BD]
- Código FVU (si es rechazo) .............. [BD]
- Puesto donde se rechazó ................. [BD]
- Fecha de finalización ................... [AUTO] (se toma el día que se llena)

----------------------------------------------------------------------
D4. FACTURA
----------------------------------------------------------------------
Proceso que controla: Administrativa y financiera
Quién la llena: Auxiliares adminitrativos
Campos:
- N° factura .............................. [MANUAL]
- N° consecutivo de la app ................ [AUTO]
- Cliente, orden de producción ............ [HEREDA D2]
- Llantas terminadas (serie, medida, rin, banda, código de producto terminado solicitado) ... [HEREDA D3]
- Precio por servicio .................... [MANUAL] (sale del software contable)
- ... (completar)

----------------------------------------------------------------------
D5. DOCUMENTO DE RECHAZO
----------------------------------------------------------------------
Proceso que controla: Administrativa y financiera
Quién la llena: Auxiliares administrativos
Campos:
- Consecutivo ............................. [AUTO]
- Cliente, orden de producción ............ [HEREDA D2]
- Llantas rechazadas (serie, medida, rin, código FVU) .. [HEREDA D3]

----------------------------------------------------------------------
D6. REMISIÓN
----------------------------------------------------------------------
Proceso que controla: Logística
Quién lo llena: Coordinador logístico
Quién lo firma: Cliente, al recibir del operador logístico
Campos:
- Consecutivo ............................. [AUTO]
- Datos de la orden de producción ......... [HEREDA D2]
- N° factura y/o N° documento de rechazo .. [HEREDA D4 / D5]
- Detalle de llantas entregadas ........... [HEREDA D4 / D5]
- Operador que entrega .................... [AUTO] (se toma de quien esté en la app)
- Firma del cliente ....................... [FIRMA] (nombre responsable del cliente)
- Foto de la hoja firmada ................. [IMAGEN] (en caso de que el cliente solicite firma con sello físico)

----------------------------------------------------------------------
D7. COMPRAS E INVENTARIOS
----------------------------------------------------------------------
Proceso que controla: Compras e inventarios
Funciones:
- Entrada de materias primas (banda, caucho, goma, cemento, parches):
  proveedor [BD], referencia [BD], lote [MANUAL], cantidad [MANUAL],
  costo unitario [MANUAL], fecha [AUTO].
- Salida automática por consumo registrado en D3.
- Ajustes de inventario (con permiso).
- Costo por llanta = suma de consumos x costo unitario [AUTO].

======================================================================
6. BASES DE DATOS CERRADAS (catálogos) - completar o enviar listas
======================================================================
- Clientes y sus sedes / patios (se crean por el administrador)
- Marcas de llantas con medidas (ancho / alto / rin)
- Marcas y diseños de bandas con referencias
- Materias primas: caucho, goma, cemento, disolvente, orbicushon (se toman de compras e inventarios)
- Parches (estas son las únicas referencias: 20, 22, 35, 40, 42, 44, 46, 8)
- Códigos FVU de rechazo
- Motivos de rechazo obvio (con código)
- Proveedores (se crean por los usuarios de costos e inventarios)
- Usuarios y roles (RTC, operador logístico, coordinador logístico,
  supervisor de planta, auxiliar administrativo, compras/inventarios, admin)

======================================================================
7. CONEXIONES ENTRE DOCUMENTOS (resumen)
======================================================================
D1 -> D2 : cliente, sede, diseño de banda, N° orden de reencauche
D2 -> D3 : una ficha por cada llanta (serie, marca, medida, banda)
D3 -> D4 : llantas terminadas y reparaciones hechas
D3 -> D5 : llantas rechazadas con código FVU
D3 -> D7 : consumo de materia prima (descarga inventario y costo)
D2 + D4 + D5 -> D6 : datos de la orden + factura y/o rechazo

======================================================================
8. PREGUNTAS ABIERTAS
======================================================================
1. ¿La factura se genera en esta app o se toma el número del software
   contable / facturación electrónica? 
   -> Se toma manual del software contable
2. ¿Qué cambios de banda se permiten después de D1 y quién los autoriza?
   -> Por definir
3. ¿Cuáles son los puestos de trabajo y qué registra cada uno?
   -> No se necesitan
4. ¿En qué unidades se miden caucho, goma y cemento (kg, g, metros)?
   -> kg
5. ¿Las llantas tienen alguna marca o código propio (etiqueta, código de
   barras, QR) para identificarlas en planta?
    -> Tienen un DOT que se toma de la llanta, serie que se toma del número de fuego de la llanta (el que usan los clientes para marcarla) y serial que se le pone en la ficha de trabajo para marcar la llanta internamente (este servirá para hacerle seguimiento a futuro si esa llanta se vuelve a reencauchar y tener indicadores de cantidad de vidas por llanta)
6. ¿Una orden de reencauche puede generar varias órdenes de producción?
   -> La orden de reencauche solo es para hacer el pedido por parte del cliente o departamento comercial, el proceso se empieza a controlar con la orden de producción que es donde se identifica qué llantas en realidad están listas para recolección.
7. ¿Se necesita trabajar sin internet en patio o planta?
   -> Es lo ideal, pero dependemos de las plataformas. La orden de reencauche y la remisión son las que tendrán un referente en papel, para que el operador logístico puede llegar a la planta y llenarla ahí y para poder tener firmas físicas para los clientes que los solicitan.
8. ¿Qué reportes se necesitan para auditorías (Michelin / ISO)?
   -> Se definirán después, pero lo importante es poder descargar todas las listas en .csv y un excel con todas las columnas.

======================================================================
9. FASES DE CONSTRUCCIÓN
======================================================================
Fase 1: catálogos, usuarios y roles; D1 y D2 (con firma).
Fase 2: D3 ficha de trabajo por puestos + rechazos FVU.
Fase 3: D7 inventarios y costos (consumos desde D3).
Fase 4: D4, D5 y D6 (facturación, rechazo, entrega).
Fase 5: reportes, trazabilidad e indicadores.
