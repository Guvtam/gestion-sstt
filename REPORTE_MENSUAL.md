# Resumen mensual SSTT

Nueva página: `/resumen-mensual/`, en **Análisis → Resumen mensual**.

## Criterios acordados

- Año seleccionable, doce columnas mensuales y total general.
- Visión **Período facturado · 21 al 20**: el mes es el de la fecha de cierre del período guardado. Noviembre representa 21/10–20/11. Cada complemento pertenece al período que regulariza, aunque se haya registrado después.
- Visión **Mes calendario**: se utiliza la finalización actual de la ODT en horario local de Chile, del primer al último día del mes. Un complemento puede ubicarse en otro mes o año respecto del período facturado. Una ODT sin finalización no se ubica en calendario; se informa cuántas existen en períodos del año consultado.
- Los montos y nombres de servicios facturados proceden de `FacturacionODT.monto_facturado` y `servicio_facturado`. Las modificaciones posteriores del monto o servicio de la ODT no alteran esos históricos.
- Se cuentan ODT facturadas únicas, incluidas las de monto cero. Varias requisiciones y complementos de un contratista se suman en su misma fila. La relación única de facturación con ODT evita duplicados.
- El selector permite monto CLP o cantidad de servicios. El filtro por servicio aplica a todas las tablas; normaliza mayúsculas y tildes sin confundir servicios diferentes.
- La tabla de servicios es el total de facturación del año/visión/servicio. La de contratistas excluye responsables con prefijo T. INTERNO. Si existen internos facturados, sus registros se muestran en otra tabla para reconciliar el total.
- La actividad interna es una tabla separada de cantidades: ODT finalizadas, facturadas o no, con responsable T. INTERNO (contratista y, si está vacío, técnico). Usa finalización 21–20 o calendario según la visión. Su cantidad no se suma al total facturado. No representa pagos de personal interno.
- El historial acredita facturación registrada, no transferencia bancaria. No se modifica información ni se ejecuta sincronización con SoftGuard.

El Excel entregado se utilizó como referencia de estructura y de agrupación por finalización. **No se importaron sus datos al sistema**. Los meses sin facturación registrada en la base local se muestran en cero, aunque el Excel contenga información adicional.

## Acceso y rendimiento

Usuarios activos con `ver_bandeja_sstt` y `revisar_pago_sstt`, excluyendo coordinadores y perfiles limitados de nueva instalación. La nueva pantalla no amplía sus alcances financieros. No requiere permisos nuevos ni migraciones de esquema.

El resumen usa dos consultas agregadas locales; la vista calendario añade una consulta de registros sin fecha. No carga las ODT completas, no consulta SQL Server y no utiliza consultas por cada fila. Los selectores de años también se obtienen con consultas agrupadas locales.

## Probar en Raspberry, sin fusionar ni actualizar Windows

Usar exclusivamente `/home/tamara/gestion-sstt-prueba` y `config.settings_prueba`. Mantener desactivada la sincronización automática de pruebas. La base ya copiada desde Windows se conserva; no hace falta reemplazarla.

1. Entrar a la Raspberry y ejecutar una línea a la vez:

```bash
cd /home/tamara/gestion-sstt-prueba
source .venv/bin/activate
git status --short --branch
```

Si solo hay cambios en caché `.pyc`, restaurar únicamente esos archivos:

```bash
git restore -- ':(glob)**/__pycache__/*.pyc'
```

No descartar cambios de código ni configuraciones locales. Conservar el respaldo local de settings. Si aparecen otros cambios, revisarlos antes de cambiar de versión.

2. Detener la web de pruebas y cambiar a la rama:

```bash
sudo systemctl stop sstt-prueba
git fetch origin mejora/servicios-multiples-resumen
git switch --detach FETCH_HEAD
python manage.py check --settings=config.settings_prueba
python manage.py collectstatic --noinput --settings=config.settings_prueba
sudo cp -a /home/tamara/sstt-datos-prueba/static/. /var/www/sstt-prueba/static/
sudo systemctl start sstt-prueba
systemctl is-active sstt-prueba nginx cloudflared
```

Si un paso falla, detenerse y revisar el mensaje; no ejecutar los siguientes a ciegas. Los tres servicios deben indicar `active`.

3. Abrir `https://sstt-pruebas.odts.win/resumen-mensual/`, con una cuenta administradora o supervisora, y pulsar Ctrl+F5.

### Validación funcional

- Seleccionar el año y vista 21–20. Comparar el total del mes con el período correspondiente del historial y sumar sus requisiciones y complementos.
- Cambiar a cantidad: comparar ODT únicas, no número de requisiciones.
- Seleccionar un servicio y comprobar que cambian todas las tablas.
- Alternar a calendario: las ODT cambian de mes por su finalización, manteniendo los importes históricos.
- Revisar los servicios internos con cantidades, incluso al seleccionar monto en las tablas facturadas.
- Probar un año vacío y el acceso con un coordinador; este no debe acceder al resumen global.

## Pruebas

812 pruebas correctas en la batería completa (17 nuevas del reporte), incluyendo límites locales del día 20/21, cambio de año, complementos, snapshots, filtros, monto cero, totales, permisos y consultas sin escrituras. No se han modificado Windows ni las bases de los servidores desde el desarrollo.

## Filtro de cliente / segmento (Excel)

Opciones: Todas, Coca Cola, Cruz Verde, SAAM, Abastible, Tattersall, B2B, B2C, Preventivos y Renovación. Se combinan con año, visión, medida y servicio; afectan todas las matrices, tarjetas y advertencias de ODT sin fecha. Las coincidencias de clientes usan palabras del nombre de la cuenta (sin distinguir mayúsculas; se admiten Coca-Cola/Coca Cola, Cruzverde/Cruz Verde y Tattersal/Tattersall).

B2B/B2C usa la clasificación local actual guardada en la ODT, igual que los filtros SQL de otros reportes. No existe un snapshot histórico de cliente/segmento en FacturacionODT: si cambia la cuenta o clasificación de la ODT, puede cambiar la distribución por cliente. Los montos y servicios facturados conservan sus snapshots. B2B/B2C no excluye las grandes cuentas: son filtros independientes, como en el Excel; no deben sumarse entre sí como categorías excluyentes.

Preventivos y Renovación utilizan las categorías existentes de servicios. Al combinarlas con un servicio incompatible, el reporte muestra cero. El filtro no escribe datos ni altera permisos.

Validación adicional del filtro: 818 pruebas correctas (6 nuevas), sin migraciones pendientes. Windows no fue modificado.

## Monto y cantidad en una celda

En modo monto, cada celda muestra el importe CLP y debajo su cantidad de servicios en tamaño menor. Incluye meses, total por fila y total general; también internos facturados si existen. La tabla de actividad interna y el modo cantidad mantienen solo cantidades. Los servicios de monto cero siguen contándose. Ambos datos se calculan del mismo conjunto filtrado y no agregan consultas SQL. Al actualizar en Raspberry, ejecutar collectstatic y copiar a Nginx como en los pasos anteriores, antes de reiniciar.

### Presentación original conservada

Se conservan el encabezado oscuro, colores alternos, tipografía, anchos y espaciado originales de las tablas mensuales. Solo se separa cada monto de su cantidad ODT, pequeña y gris debajo. Se retira la clase ejecutivo-matriz para evitar que sus estilos cambien toda la tabla. No se alteran filtros ni datos. Actualizar estáticos y renovar la página con Ctrl+F5.

### Sin barra horizontal

Las tablas mensuales ajustan doce meses y total al ancho disponible, con primera columna de ancho proporcional y celdas adaptables. Se mantiene únicamente el desplazamiento vertical y se retiran las barras horizontales superior/inferior y su script en esta página. En pantallas estrechas los textos pueden ocupar varias líneas. No se ocultan meses ni totales; no cambian cálculos ni filtros. Requiere actualizar estáticos y Ctrl+F5.

## Diseño PR110 con cantidad añadida

Se restaura exactamente la hoja de estilos del PR110, sin modificar colores, anchos, tipografía ni barras. Solo cambia el contenido de las celdas monetarias: monto y debajo cantidad ODT pequeña y gris. La cantidad lleva estilo local para que no aparezca concatenada por caché de CSS. El modo cantidad y la actividad interna se conservan. Requiere actualizar estáticos y reiniciar.

## Selección múltiple de servicios

El selector Servicios adopta el desplegable con casillas de Gestión de pagos: buscador que ignora mayúsculas y tildes, contador, Limpiar y Aplicar. Inicialmente incluye todos los servicios disponibles para el año/cliente/visión. Buscar no modifica lo marcado. Limpiar deja cero marcados y requiere Aplicar para enviar el formulario. Sin servicios elegidos, las tablas muestran cero; no se interpreta como Todos.

Los servicios elegidos se combinan con el cliente, año, visión y modo Montos/Cantidades/Todos. Se aplican a facturación, contratistas, internos y advertencias por fechas faltantes. Los enlaces anteriores con servicio único se mantienen compatibles. No se modifican datos ni permisos. Se conserva el diseño de tablas y la ausencia de barra vertical interna en contratistas. Requiere collectstatic, copiar estáticos a Nginx y reiniciar Raspberry.
