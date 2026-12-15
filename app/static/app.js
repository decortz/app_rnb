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

// Sedes del cliente elegido
function cargarSedes(clienteId, sedeId) {
  const c = document.getElementById(clienteId), s = document.getElementById(sedeId);
  async function cargar() {
    s.innerHTML = '<option value="">—</option>';
    if (!c.value) return;
    const r = await fetch('/api/sedes/' + c.value);
    (await r.json()).forEach(x => {
      const o = new Option(x.nombre, x.id);
      if (String(x.id) === s.dataset.valor) o.selected = true;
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
