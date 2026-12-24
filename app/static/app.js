// Filas repetibles: <template id="..."> + tabla destino
function agregarFila(plantillaId, tablaId) {
  const t = document.getElementById(plantillaId);
  const tabla = document.getElementById(tablaId);
  const fila = t.content.firstElementChild.cloneNode(true);
  tabla.querySelector('tbody').appendChild(fila);
  if (window.mejorarListas) mejorarListas(fila);
  const primero = fila.querySelector('input:not([tabindex="-1"]), select:not([tabindex="-1"])');
  if (primero) primero.focus();
  return fila;
}

// Copia la última fila (útil cuando llegan varias llantas iguales); deja la serie vacía
function copiarUltima(tablaId, plantillaId) {
  const filas = document.getElementById(tablaId).querySelectorAll('tbody tr');
  const ultima = filas[filas.length - 1];
  const nueva = agregarFila(plantillaId, tablaId);
  if (!ultima || !ultima.querySelector('select')) return;
  const origen = ultima.querySelectorAll('input, select');
  nueva.querySelectorAll('input, select').forEach((c, i) => {
    if (!c.name.includes('serie')) c.value = origen[i].value;
  });
  const serie = nueva.querySelector('[name*="serie"]');
  if (serie) serie.focus();
}

document.addEventListener('click', e => {
  const b = e.target;
  if (b.dataset && b.dataset.agregar) agregarFila(b.dataset.agregar, b.dataset.tabla);
  if (b.classList && b.classList.contains('quitar')) b.closest('tr').remove();
});

// Sedes del cliente elegido (la API devuelve la lista de nombres)
function cargarSedes(clienteId, sedeId) {
  const c = document.getElementById(clienteId), s = document.getElementById(sedeId);
  async function cargar() {
    s.innerHTML = '<option value="">—</option>';
    if (!c.value) return;
    const r = await fetch('/api/sedes/' + c.value);
    (await r.json()).forEach(nombre => {
      const o = new Option(nombre, nombre);
      if (nombre === s.dataset.valor) o.selected = true;
      s.add(o);
    });
  }
  c.addEventListener('change', cargar);
  cargar();
}

// Firma en pantalla (dedo o mouse)
function activarFirma(canvasId, inputId, limpiarId, formId) {
  const cv = document.getElementById(canvasId), ctx = cv.getContext('2d');
  let dibujando = false, hayTrazo = false;
  function ajustar() {
    const r = cv.getBoundingClientRect();
    cv.width = r.width; cv.height = r.height;
    ctx.lineWidth = 2.5; ctx.lineCap = 'round'; ctx.strokeStyle = '#000';
    hayTrazo = false;
  }
  function pos(e) { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  cv.addEventListener('pointerdown', e => { dibujando = true; ctx.beginPath(); ctx.moveTo(...pos(e)); cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove', e => { if (!dibujando) return; ctx.lineTo(...pos(e)); ctx.stroke(); hayTrazo = true; });
  cv.addEventListener('pointerup', () => dibujando = false);
  document.getElementById(limpiarId).addEventListener('click', () => { ctx.clearRect(0, 0, cv.width, cv.height); hayTrazo = false; });
  document.getElementById(formId).addEventListener('submit', () => {
    document.getElementById(inputId).value = hayTrazo ? cv.toDataURL('image/png') : '';
  });
  ajustar();
}

// D2: primero se eligen los servicios y la cantidad; luego aparece una fila por llanta.
// servicios = [[clave, nombre], ...]; prepararFila(tr) llena las listas dependientes de cada fila.
function activarServicios(servicios, prepararFila) {
  prepararFila = prepararFila || (() => {});
  const nombres = Object.fromEntries(servicios);
  const tipos = servicios.map(s => s[0]);
  function tabla(t) { return document.getElementById('tabla-' + t).querySelector('tbody'); }
  function filas(t) { return [...tabla(t).querySelectorAll('tr')].filter(tr => tr.querySelector('td')); }
  function numerar(t) { filas(t).forEach((tr, i) => tr.querySelector('.num').textContent = i + 1); }
  function sincronizar(t) {
    const activo = document.getElementById('srv-' + t).checked;
    const cant = document.getElementById('cant-' + t);
    const bloque = document.getElementById('bloque-' + t);
    cant.disabled = !activo; cant.required = activo;
    bloque.style.display = activo ? '' : 'none';
    bloque.querySelectorAll('input, select').forEach(c => c.disabled = !activo);
    if (!activo) { contar(); return; }
    const n = Math.max(0, Math.min(200, parseInt(cant.value || 0)));
    let actuales = filas(t);
    while (actuales.length < n) {
      const fila = document.getElementById('fila-' + t).content.firstElementChild.cloneNode(true);
      tabla(t).appendChild(fila); prepararFila(fila); actuales = filas(t);
    }
    while (actuales.length > n) {
      const ultima = actuales[actuales.length - 1];
      const conDatos = [...ultima.querySelectorAll('input:not([type=hidden]), select')].some(c => c.value);
      if (conDatos && !confirm('La llanta ' + actuales.length + ' de ' + nombres[t] + ' tiene datos. ¿Quitarla?')) {
        cant.value = actuales.length; break;
      }
      ultima.remove(); actuales = filas(t);
    }
    numerar(t); contar();
  }
  function contar() {
    const partes = tipos.filter(t => document.getElementById('srv-' + t).checked)
      .map(t => nombres[t] + ': ' + filas(t).length);
    document.getElementById('conteo').textContent = partes.length ? 'Total por servicio · ' + partes.join(' · ') : '';
  }
  tipos.forEach(t => {
    filas(t).forEach(prepararFila);
    document.getElementById('srv-' + t).addEventListener('change', () => sincronizar(t));
    document.getElementById('cant-' + t).addEventListener('input', () => sincronizar(t));
    tabla(t).addEventListener('click', e => {
      if (!e.target.classList.contains('quitar')) return;
      e.stopPropagation();
      e.target.closest('tr').remove();
      document.getElementById('cant-' + t).value = filas(t).length;
      numerar(t); contar();
    });
    sincronizar(t);
  });
  // Copia marca, medida, diseño, rin y banda de la primera llanta a las demás
  document.addEventListener('click', e => {
    const t = e.target.dataset && e.target.dataset.copiar;
    if (!t) return;
    const fs = filas(t);
    if (!fs.length) return;
    const origen = fs[0].querySelectorAll('select');
    fs.slice(1).forEach(tr => {
      tr.querySelectorAll('select').forEach((s, i) => s.dataset.valor = origen[i].value);
      prepararFila(tr);
    });
  });
}

// Listas dependientes de la D2 (catalogo_llantas: {marca: {medida: [diseños]}}):
// medida según la marca, diseño original según marca y medida, y diseño de banda según medida y rin
// (catalogo_reencauche: {"medida|rin": [[valor, texto]]}; si la medida no está, los de ese rin). Algunos servicios no llevan banda.
function listasLlanta(marcas, solicitables) {
  function opciones(select, valores, valor) {
    if (!select || select.type === 'hidden') return;
    select.innerHTML = '<option value="">—</option>';
    valores.forEach(v => { const o = new Option(v[1], v[0]); if (String(v[0]) === String(valor)) o.selected = true; select.add(o); });
  }
  const campo = (tr, n) => tr.querySelector('[name="ll_' + n + '[]"]');
  function llenarMedidas(tr, valor) {
    const medidas = Object.keys(marcas[campo(tr, 'marca').value] || {});
    opciones(campo(tr, 'medida'), medidas.map(m => [m, m]), valor);
  }
  function llenarDisenos(tr, valor) {
    const disenos = (marcas[campo(tr, 'marca').value] || {})[campo(tr, 'medida').value] || [];
    const sel = campo(tr, 'diseno');
    opciones(sel, disenos.map(d => [d, d]), valor);
    if (sel) sel.required = disenos.length > 0;
  }
  function llenarBandas(tr, valor) {
    const rin = campo(tr, 'rin').value;
    const lista = solicitables[campo(tr, 'medida').value + '|' + rin] || solicitables[rin] || [];
    opciones(campo(tr, 'banda'), lista, valor);
  }
  function prepararFila(tr) {
    const marca = campo(tr, 'marca'), rin = campo(tr, 'rin');
    if (!marca) return;
    if (marca.dataset.valor !== undefined) marca.value = marca.dataset.valor;
    if (rin.dataset.valor !== undefined) rin.value = rin.dataset.valor;
    llenarMedidas(tr, campo(tr, 'medida').dataset.valor);
    llenarDisenos(tr, (campo(tr, 'diseno') || {dataset: {}}).dataset.valor);
    const banda = campo(tr, 'banda');
    if (banda && banda.type !== 'hidden') llenarBandas(tr, banda.dataset.valor);
  }
  document.addEventListener('change', e => {
    const tr = e.target.closest && e.target.closest('tr');
    if (!tr) return;
    if (e.target.name === 'll_marca[]') { llenarMedidas(tr, ''); llenarDisenos(tr, ''); }
    if (e.target.name === 'll_medida[]') llenarDisenos(tr, '');
    // Al cambiar medida o rin se conserva la banda pedida si también sirve para la nueva medida
    if (['ll_marca[]', 'll_medida[]', 'll_rin[]'].includes(e.target.name) && campo(tr, 'banda'))
      llenarBandas(tr, campo(tr, 'banda').value);
  });
  return prepararFila;
}

// Muestra tantas filas como indique un campo de cantidad (sin borrar filas con datos)
function filasPorCantidad(cantidadId, tablaId, plantillaId) {
  const cant = document.getElementById(cantidadId);
  const tbody = document.getElementById(tablaId).querySelector('tbody');
  const filas = () => [...tbody.querySelectorAll('tr')].filter(tr => tr.querySelector('td'));
  function ajustar() {
    const n = Math.max(0, Math.min(200, parseInt(cant.value || 0)));
    let fs = filas();
    while (fs.length < n) { tbody.appendChild(document.getElementById(plantillaId).content.firstElementChild.cloneNode(true)); fs = filas(); }
    while (fs.length > n) {
      const ultima = fs[fs.length - 1];
      const conDatos = [...ultima.querySelectorAll('input:not([type=hidden]), select')].some(c => c.value);
      if (conDatos && !confirm('La fila ' + fs.length + ' tiene datos. ¿Quitarla?')) { cant.value = fs.length; break; }
      ultima.remove(); fs = filas();
    }
    fs.forEach((tr, i) => { const n = tr.querySelector('.num'); if (n) n.textContent = i + 1; });
  }
  cant.addEventListener('input', ajustar);
  ajustar();
}

// Reduce las fotos del celular (varios MB) a ~1600 px en JPEG antes de enviarlas.
// Si el navegador no puede leer la imagen (por ejemplo HEIC fuera de Safari), se envía la original.
function reducirFoto(input, maxLado = 1600, calidad = 0.75) {
  input.addEventListener('change', async () => {
    const archivo = input.files && input.files[0];
    if (!archivo || !archivo.type.startsWith('image/') || archivo.size < 500 * 1024) return;
    const aviso = input.parentElement.querySelector('.foto-estado') || document.createElement('small');
    aviso.className = 'foto-estado';
    input.after(aviso);
    aviso.textContent = 'Preparando la foto…';
    try {
      const img = await createImageBitmap(archivo, { imageOrientation: 'from-image' });
      const escala = Math.min(1, maxLado / Math.max(img.width, img.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(img.width * escala);
      canvas.height = Math.round(img.height * escala);
      canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', calidad));
      if (!blob || blob.size >= archivo.size) { aviso.textContent = ''; return; }
      const nombre = archivo.name.replace(/\.[^.]+$/, '') + '.jpg';
      const dt = new DataTransfer();
      dt.items.add(new File([blob], nombre, { type: 'image/jpeg' }));
      input.files = dt.files;
      aviso.textContent = `Foto lista (${Math.round(blob.size / 1024)} KB).`;
    } catch (e) {
      aviso.textContent = '';
    }
  });
}

// Evita enviar dos veces el mismo formulario mientras sube la foto
function bloquearDobleEnvio(form) {
  form.addEventListener('submit', () => {
    form.querySelectorAll('button[type=submit], button:not([type])').forEach(b => {
      b.disabled = true;
      b.dataset.texto = b.textContent;
      b.textContent = 'Guardando…';
    });
  });
}

// Si el usuario vuelve atrás con el navegador, los botones quedan habilitados de nuevo
window.addEventListener('pageshow', () => {
  document.querySelectorAll('button[data-texto]').forEach(b => {
    b.disabled = false;
    b.textContent = b.dataset.texto;
  });
});

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('input[type=file][name=foto]').forEach(i => {
    reducirFoto(i);
    if (i.form) bloquearDobleEnvio(i.form);
  });
});

// Menú lateral: en celular se abre encima del contenido; en pantalla grande se reduce a íconos
(function () {
  const boton = document.getElementById('abrir-menu');
  if (!boton) return;
  const movil = () => window.matchMedia('(max-width: 900px)').matches;
  function cerrarMovil() {
    document.body.classList.remove('menu-abierto');
    boton.setAttribute('aria-expanded', 'false');
  }
  boton.addEventListener('click', () => {
    if (movil()) {
      const abierto = document.body.classList.toggle('menu-abierto');
      boton.setAttribute('aria-expanded', String(abierto));
    } else {
      const cerrado = document.documentElement.classList.toggle('menu-cerrado');
      localStorage.setItem('menu-cerrado', cerrado ? '1' : '0');
      boton.setAttribute('aria-expanded', String(!cerrado));
    }
  });
  document.getElementById('velo').addEventListener('click', cerrarMovil);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') cerrarMovil(); });
  if (!movil()) boton.setAttribute('aria-expanded', String(!document.documentElement.classList.contains('menu-cerrado')));
})();

// Color de cada estado de la llanta
document.querySelectorAll('.estado').forEach(e => {
  const t = e.textContent.trim().toLowerCase();
  if (t.startsWith('rechaz')) e.classList.add('e-rechazo');
  else if (t === 'finalizada' || t === 'entregada') e.classList.add('e-listo');
  else if (t.startsWith('en proceso')) e.classList.add('e-alerta');
  else e.classList.add('e-proceso');
});

// ---------------------------------------------------------------- Listas con buscador
// Cada <select> de la app se muestra como una caja de texto: el usuario escribe (y ve lo que
// escribe) y la lista se filtra poco a poco. El <select> original sigue en el formulario
// (oculto) con el valor elegido, así el servidor y las listas dependientes funcionan igual.
// Filtro: sin tildes ni mayúsculas, cada palabra por separado, y también ignorando puntos,
// barras y otros símbolos ("29580" encuentra "295/80"). Para excluir un select: data-simple.
(function () {
  const MAX = 150;  // opciones visibles a la vez
  const norm = t => (t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const soloAlnum = t => t.replace(/[^a-z0-9ñ]/g, '');
  const panel = document.createElement('ul');
  panel.className = 'combo-lista';
  panel.setAttribute('role', 'listbox');
  panel.hidden = true;
  let activo = null;   // {sel, caja, items, i}

  const etiqueta = o => o ? o.textContent.trim() : '';
  const esVacia = o => !o || o.value === '';

  function mostrarValor(sel) {
    const caja = sel._caja;
    if (!caja) return;
    const o = sel.selectedOptions[0];
    caja.value = esVacia(o) ? '' : etiqueta(o);
    const vacia = [...sel.options].find(esVacia);
    caja.placeholder = vacia && etiqueta(vacia) !== '—' ? etiqueta(vacia) : 'Escriba para buscar…';
    caja.disabled = sel.disabled;
    caja.required = false;
  }

  function coincide(texto, palabras) {
    const n = norm(texto), a = soloAlnum(n);
    return palabras.every(p => n.includes(p) || (soloAlnum(p) && a.includes(soloAlnum(p))));
  }

  function resaltar(texto, palabras) {
    const li = document.createDocumentFragment();
    const n = norm(texto);
    const p = palabras.find(x => n.includes(x));
    const k = p ? n.indexOf(p) : -1;
    if (k < 0 || n.length !== texto.length) { li.append(texto); return li; }
    const b = document.createElement('b');
    b.textContent = texto.slice(k, k + p.length);
    li.append(texto.slice(0, k), b, texto.slice(k + p.length));
    return li;
  }

  function ubicar() {
    if (!activo) return;
    const r = activo.caja.getBoundingClientRect();
    const abajo = window.innerHeight - r.bottom, arriba = r.top;
    const alto = Math.min(300, Math.max(abajo, arriba) - 12);
    panel.style.left = r.left + 'px';
    panel.style.width = Math.max(r.width, 220) + 'px';
    panel.style.maxHeight = alto + 'px';
    if (abajo < 200 && arriba > abajo) { panel.style.top = ''; panel.style.bottom = (window.innerHeight - r.top + 4) + 'px'; }
    else { panel.style.bottom = ''; panel.style.top = (r.bottom + 4) + 'px'; }
  }

  function pintar(filtro) {
    const { sel } = activo;
    const palabras = norm(filtro).split(/\s+/).filter(Boolean);
    const todas = [...sel.options].filter(o => !o.disabled && !esVacia(o));
    const items = palabras.length ? todas.filter(o => coincide(etiqueta(o), palabras)) : todas;
    panel.innerHTML = '';
    items.slice(0, MAX).forEach((o, i) => {
      const li = document.createElement('li');
      li.setAttribute('role', 'option');
      li.dataset.i = i;
      if (o.selected) li.classList.add('elegida');
      li.append(resaltar(etiqueta(o), palabras));
      panel.appendChild(li);
    });
    const aviso = document.createElement('li');
    aviso.className = 'combo-aviso';
    if (!items.length) { aviso.textContent = todas.length ? 'Sin resultados para "' + filtro + '"' : 'No hay opciones'; panel.appendChild(aviso); }
    else if (items.length > MAX) { aviso.textContent = (items.length - MAX) + ' más… siga escribiendo para filtrar'; panel.appendChild(aviso); }
    activo.items = items.slice(0, MAX);
    const actual = activo.items.findIndex(o => o.selected);
    marcar(palabras.length ? 0 : Math.max(actual, 0), !palabras.length);
  }

  function marcar(i, centrar) {
    if (!activo || !activo.items.length) { if (activo) activo.i = -1; return; }
    activo.i = Math.max(0, Math.min(i, activo.items.length - 1));
    panel.querySelectorAll('li[data-i]').forEach(li => li.classList.toggle('activa', +li.dataset.i === activo.i));
    const li = panel.querySelector('li.activa');
    if (li) li.scrollIntoView({ block: centrar ? 'center' : 'nearest' });
  }

  function abrir(sel) {
    if (activo && activo.sel !== sel) cerrar(false);
    activo = { sel, caja: sel._caja, items: [], i: -1 };
    if (!panel.isConnected) document.body.appendChild(panel);
    panel.hidden = false;
    activo.caja.setAttribute('aria-expanded', 'true');
    pintar('');
    ubicar();
  }

  function elegir(o) {
    const { sel } = activo;
    const cambio = sel.value !== (o ? o.value : '');
    if (o) o.selected = true; else sel.value = '';
    cerrar(false);
    if (cambio) sel.dispatchEvent(new Event('change', { bubbles: true }));
  }

  // Al salir sin elegir: si lo escrito corresponde a una sola opción, se toma; si se borró, queda vacío
  function cerrar(confirmar) {
    if (!activo) return;
    const { sel, caja, items } = activo;
    if (confirmar) {
      const texto = norm(caja.value);
      const exacta = [...sel.options].find(o => !esVacia(o) && norm(etiqueta(o)) === texto);
      if (!texto && [...sel.options].some(esVacia)) { elegir(null); return; }
      if (exacta) { elegir(exacta); return; }
      if (texto && items.length === 1) { elegir(items[0]); return; }
    }
    panel.hidden = true;
    caja.setAttribute('aria-expanded', 'false');
    activo = null;
    mostrarValor(sel);
  }

  function mejorar(sel) {
    if (sel._caja || sel.multiple || sel.dataset.simple !== undefined || sel.closest('template')) return;
    const envoltura = document.createElement('span');
    envoltura.className = 'combo';
    sel.parentNode.insertBefore(envoltura, sel);
    envoltura.appendChild(sel);
    const caja = document.createElement('input');
    caja.type = 'text';
    caja.className = 'combo-caja';
    caja.autocomplete = 'off';
    caja.spellcheck = false;
    caja.setAttribute('role', 'combobox');
    caja.setAttribute('aria-autocomplete', 'list');
    caja.setAttribute('aria-expanded', 'false');
    const lbl = sel.closest('label');
    if (sel.id) { caja.id = sel.id + '-buscar'; }
    if (!lbl) {  // en tablas, el nombre de la columna
      const td = sel.closest('td'), tabla = sel.closest('table');
      const th = td && tabla && tabla.querySelectorAll('tr th')[td.cellIndex];
      caja.setAttribute('aria-label', th ? th.textContent.trim() : (sel.name || '').replace(/[_\[\]]+/g, ' ').trim());
    }
    sel.tabIndex = -1;
    sel.setAttribute('aria-hidden', 'true');
    sel.classList.add('combo-oculto');
    envoltura.appendChild(caja);
    sel._caja = caja;
    caja._sel = sel;
    mostrarValor(sel);
    new MutationObserver(() => { if (!activo || activo.sel !== sel) mostrarValor(sel); else pintar(caja.value); })
      .observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'] });

    caja.addEventListener('focus', () => { abrir(sel); caja.select(); });
    caja.addEventListener('click', () => { if (!activo) { abrir(sel); } });
    caja.addEventListener('input', () => { if (!activo) abrir(sel); pintar(caja.value); ubicar(); });
    caja.addEventListener('blur', () => setTimeout(() => {
      if (activo && activo.sel === sel && document.activeElement !== caja) cerrar(true);
    }, 120));
    caja.addEventListener('keydown', e => {
      if (!activo) { if (e.key === 'ArrowDown') { abrir(sel); e.preventDefault(); } return; }
      if (e.key === 'ArrowDown') { marcar(activo.i + 1); e.preventDefault(); }
      else if (e.key === 'ArrowUp') { marcar(activo.i - 1); e.preventDefault(); }
      else if (e.key === 'Enter') { e.preventDefault(); if (activo.items[activo.i]) elegir(activo.items[activo.i]); }
      else if (e.key === 'Escape') { e.stopPropagation(); cerrar(false); }
      else if (e.key === 'Tab') { cerrar(true); }
    });
    // Si el navegador avisa "complete este campo" sobre el select oculto, se pasa a la caja
    sel.addEventListener('focus', () => caja.focus());
    sel.addEventListener('invalid', () => envoltura.classList.add('combo-error'));
    sel.addEventListener('change', () => { envoltura.classList.remove('combo-error'); if (!activo || activo.sel !== sel) mostrarValor(sel); });
  }

  // El código que cambia el valor del select (por ejemplo "copiar la primera llanta") también actualiza la caja
  ['value', 'selectedIndex'].forEach(prop => {
    const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
    Object.defineProperty(HTMLSelectElement.prototype, prop, {
      get: d.get, configurable: true,
      set(v) { d.set.call(this, v); if (this._caja && !(activo && activo.sel === this)) mostrarValor(this); },
    });
  });

  panel.addEventListener('mousedown', e => e.preventDefault());  // no quitar el foco de la caja
  panel.addEventListener('click', e => {
    const li = e.target.closest('li[data-i]');
    if (li && activo) elegir(activo.items[+li.dataset.i]);
  });
  window.addEventListener('resize', ubicar);
  document.addEventListener('scroll', e => { if (activo && !panel.contains(e.target)) ubicar(); }, true);
  document.addEventListener('reset', e => setTimeout(() => e.target.querySelectorAll('select').forEach(mostrarValor)));

  function mejorarTodo(raiz) {
    if (raiz.tagName === 'SELECT') mejorar(raiz);
    else if (raiz.querySelectorAll) raiz.querySelectorAll('select').forEach(mejorar);
  }
  window.mejorarListas = mejorarTodo;
  mejorarTodo(document.body);
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1 && n !== panel) mejorarTodo(n); })))
    .observe(document.body, { childList: true, subtree: true });
})();

// Ficha de trabajo (D3): marca, producto, banda y ancho se filtran entre sí con las combinaciones
// del catálogo de reencauche. Cuando queda una sola, se muestra su receta (nadie la digita).
function combinarBandas(filas, inicial, pedido) {
  const campos = { marca: 'f-marca', codigo_producto: 'f-producto', codigo_banda: 'f-banda', ancho: 'f-ancho' };
  const textos = { marca: 'marca_texto', codigo_producto: 'producto_texto', codigo_banda: 'banda_texto', ancho: 'ancho_texto' };
  const nombres = Object.keys(campos);
  const sel = n => document.getElementById(campos[n]);
  const estado = Object.fromEntries(nombres.map(n => [n, inicial[n] || '']));
  const cumple = (f, sin) => nombres.every(n => n === sin || !estado[n] || f[n] === estado[n]);
  const posibles = n => new Map(filas.filter(f => cumple(f, n)).map(f => [f[n], f[textos[n]]]));

  function pintar() {
    nombres.forEach(n => {
      const s = sel(n);
      s.innerHTML = '<option value="">—</option>';
      posibles(n).forEach((texto, valor) => s.add(new Option(texto, valor)));
      s.value = estado[n];
    });
    const f = estado.codigo_producto && estado.codigo_banda ? filas.find(x => cumple(x)) : null;
    document.querySelectorAll('[data-receta]').forEach(x => {
      x.value = !f ? '' : f[x.dataset.receta] === '' ? 'Sin dato en el catálogo' : f[x.dataset.receta];
    });
    document.getElementById('aviso-banda').hidden = !f || !pedido.diseno
      || (f.producto_diseno === pedido.diseno && f.marca === pedido.marca);
  }
  // Lo que ya solo tiene una opción se llena solo
  function completar(cambiado) {
    let hubo = true;
    while (hubo) {
      hubo = false;
      nombres.forEach(n => {
        if (n === cambiado || estado[n]) return;
        const p = [...posibles(n).keys()];
        if (p.length === 1) { estado[n] = p[0]; hubo = true; }
      });
    }
  }
  nombres.forEach(n => sel(n).addEventListener('change', () => {
    estado[n] = sel(n).value;
    if (estado[n]) completar(n);
    pintar();
  }));
  document.getElementById('limpiar-banda').addEventListener('click', () => {
    nombres.forEach(n => estado[n] = '');
    pintar();
  });
  if (nombres.some(n => estado[n])) completar();
  pintar();
}
