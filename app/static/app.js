// Filas repetibles: <template id="..."> + tabla destino
function agregarFila(plantillaId, tablaId) {
  const t = document.getElementById(plantillaId);
  const tabla = document.getElementById(tablaId);
  const fila = t.content.firstElementChild.cloneNode(true);
  tabla.querySelector('tbody').appendChild(fila);
  const primero = fila.querySelector('input, select');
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
// prepararFila(tr) llena las listas dependientes de cada fila nueva.
function activarServicios(tipos, prepararFila) {
  prepararFila = prepararFila || (() => {});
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
      if (conDatos && !confirm('La llanta ' + actuales.length + ' de ' + t + ' tiene datos. ¿Quitarla?')) {
        cant.value = actuales.length; break;
      }
      ultima.remove(); actuales = filas(t);
    }
    numerar(t); contar();
  }
  function contar() {
    const partes = tipos.filter(t => document.getElementById('srv-' + t).checked)
      .map(t => t + ': ' + filas(t).length);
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
  // Copia marca, medida, rin y banda de la primera llanta a las demás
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

// Listas dependientes de la D2: medida según la marca (catalogo_llantas) y banda según el rin
// (catalogo_reencauche; las bandas sin rin sirven para todos).
function listasLlanta(marcas, bandas) {
  function opciones(select, valores, valor) {
    select.innerHTML = '<option value="">—</option>';
    valores.forEach(v => { const o = new Option(v[1], v[0]); if (String(v[0]) === String(valor)) o.selected = true; select.add(o); });
  }
  function llenarMedidas(tr, valor) {
    const marca = tr.querySelector('[name="ll_marca[]"]').value;
    opciones(tr.querySelector('[name="ll_medida[]"]'), (marcas[marca] || []).map(m => [m, m]), valor);
  }
  function llenarBandas(tr, valor) {
    const rin = tr.querySelector('[name="ll_rin[]"]').value;
    const lista = bandas.filter(b => rin && (!b.rin || b.rin === rin)).map(b => [b.id, b.texto]);
    opciones(tr.querySelector('[name="ll_banda[]"]'), lista, valor);
  }
  function prepararFila(tr) {
    const marca = tr.querySelector('[name="ll_marca[]"]');
    const rin = tr.querySelector('[name="ll_rin[]"]');
    if (!marca) return;
    if (marca.dataset.valor !== undefined) marca.value = marca.dataset.valor;
    if (rin.dataset.valor !== undefined) rin.value = rin.dataset.valor;
    llenarMedidas(tr, tr.querySelector('[name="ll_medida[]"]').dataset.valor);
    llenarBandas(tr, tr.querySelector('[name="ll_banda[]"]').dataset.valor);
  }
  document.addEventListener('change', e => {
    const tr = e.target.closest && e.target.closest('tr');
    if (!tr) return;
    if (e.target.name === 'll_marca[]') llenarMedidas(tr, '');
    if (e.target.name === 'll_rin[]') llenarBandas(tr, '');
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
