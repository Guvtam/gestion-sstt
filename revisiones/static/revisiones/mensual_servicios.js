/* Selector aislado: buscar no altera la selección y limpiar no aplica hasta enviar. */
(() => {
  const normalizar = valor => valor.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().trim();
  document.querySelectorAll('[data-mensual-servicios]').forEach(detalle => {
    const opciones = Array.from(detalle.querySelectorAll('.multi-option'));
    const cajas = opciones.map(opcion => opcion.querySelector('input'));
    const resumen = detalle.querySelector('[data-servicios-resumen]');
    const contador = detalle.querySelector('[data-servicios-contador]');
    const buscador = detalle.querySelector('[data-servicios-buscar]');
    const vacio = detalle.querySelector('[data-servicios-sin-resultados]');
    const actualizar = () => {
      const cantidad = cajas.filter(caja => caja.checked).length;
      resumen.textContent = cantidad + (cantidad === 1 ? ' servicio seleccionado' : ' servicios seleccionados');
      contador.textContent = cantidad + (cantidad === 1 ? ' seleccionado' : ' seleccionados');
    };
    cajas.forEach(caja => caja.addEventListener('change', actualizar));
    buscador.addEventListener('input', () => {
      const texto = normalizar(buscador.value);
      opciones.forEach(opcion => { opcion.hidden = !normalizar(opcion.textContent).includes(texto); });
      vacio.hidden = opciones.some(opcion => !opcion.hidden);
    });
    buscador.addEventListener('keydown', evento => { if (evento.key === 'Enter') evento.preventDefault(); });
    detalle.querySelector('[data-servicios-limpiar]').addEventListener('click', () => {
      cajas.forEach(caja => { caja.checked = false; });
      actualizar();
    });
    const seleccionar = detalle.querySelector('[data-servicios-seleccionar]');
    if (seleccionar) seleccionar.addEventListener('click', () => {
      actualizar();
      detalle.open = false;
      detalle.querySelector('summary').focus();
    });
    detalle.addEventListener('keydown', evento => {
      if (evento.key === 'Escape') { detalle.open = false; detalle.querySelector('summary').focus(); }
    });
    document.addEventListener('click', evento => { if (!detalle.contains(evento.target)) detalle.open = false; });
    actualizar();
  });
})();
