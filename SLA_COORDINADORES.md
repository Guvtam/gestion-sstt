# Cumplimiento SLA por coordinador

Página independiente: `/sla-coordinadores/`, en **Análisis → Cumplimiento SLA**.

## Reglas confirmadas

- Incluye ODT finalizadas del período de finalización seleccionado, facturadas o no. Incluye preventivos. La carga inicial usa el mes actual hasta hoy; permite cambiar ambas fechas.
- SLA real: hasta 48 horas corridas entre creación y finalización, inclusive. Se reutiliza `estado_sla` del sistema. Una duración superior a 48 h no cumple el SLA real.
- Justificación: códigos independientes LOG (logística), CLI (cliente), REQ (requisición) y COM (comercial) en `observaciones_insumos`, sin distinguir mayúsculas ni tildes. Acepta LOG, (CLI), REQ:, [COM] y códigos separados por delimitadores. No interpreta “comunicación”, “cliente”, “comercial”, REG ni TEC como justificaciones. No detecta COM dentro de dominios .com ni LOG dentro de archivos .log.
- SLA ajustado: cumple real + ODT fuera de plazo con al menos un código. Mantiene el denominador de ODT evaluables. Una ODT con varios códigos se cuenta una vez para el ajuste.
- Fechas ausentes o invertidas se clasifican en Revisar y no entran al denominador. El período exige fecha de finalización; una ODT sin finalización no puede ubicarse dentro de ese período.
- B2B/B2C proviene de la clasificación actual de la cuenta del sistema, usando su helper común y su regla de respaldo. No se deduce del coordinador como en el Excel. Sin clasificar se muestra como grupo aparte cuando corresponde.
- El coordinador utiliza el mismo resolver que la bandeja: asignaciones manuales, proyección y origen SoftGuard. Sin identificar es un grupo propio. Un fallo o una respuesta incompleta del resolver impide mostrar indicadores parciales: se informa que el reporte no está disponible.
- El porcentaje total se calcula con los conteos globales, no promediando porcentajes de coordinadores.

Ejemplo: 10 ODT evaluables, 6 resueltas en 48 h, 3 tardías con código y 1 tardía sin código. SLA real = 60%; ajustado = 90%. Las fechas y los estados originales no se modifican.

## Contenido y filtros

Tarjetas de total, SLA real, SLA ajustado, tardías justificadas, tardías sin justificar y revisión de fechas. Tablas y gráficos comparativos por coordinador y B2B/B2C. Desglose LOG/CLI/REQ/COM y detalle paginado de ODT con sus fechas, estado SLA, códigos detectados y fragmento de observaciones. El número abre el detalle de la ODT para revisar la observación completa.

Filtros: finalización desde/hasta, coordinador, tipo de cliente, marcas de justificación y servicios mediante selección múltiple con buscador. Inicialmente incluye todos los servicios, también la opción Sin servicio. Una selección explícita vacía muestra cero resultados. Marcas “con/sin” filtra por presencia de código incluso si la ODT ya cumple las 48 h; las columnas de tardías separan los casos fuera de plazo.

La plantilla sigue el diseño corporativo. El acceso usa los permisos de análisis global: usuario activo con `ver_bandeja_sstt` y `revisar_pago_sstt`, excluyendo coordinadores y perfiles limitados de nueva instalación. No hay permisos nuevos, migraciones ni escritura de datos.

Las ODT se leen en lotes de 250, cargando únicamente sus campos necesarios. Las cuentas y coordinadores se resuelven por lote. No se calculan preventivos/recurrencias de la página Análisis ODT, que no son necesarios para este reporte.

## Relación con el Excel entregado

Se utilizó Septiembre.xlsx como referencia de vistas y comparación. No se importaron datos de ese archivo. El Excel usa días enteros en algunas fórmulas, códigos REG/TEC y agrupación B2B/B2C por coordinador; esta página sigue las reglas confirmadas para el sistema: 48 horas corridas, LOG/CLI/REQ/COM y clasificación de cuenta. Por ello puede diferir del resultado de esas fórmulas antiguas.

## Prueba en Raspberry

Ejecutar una línea a la vez. Si un paso falla, detenerse y revisar el mensaje. Conservar cambios locales de código/configuración; restaurar solo caché de Python.

```bash
cd /home/tamara/gestion-sstt-prueba
sudo systemctl stop sstt-prueba
git restore -- ':(glob)**/__pycache__/*.pyc'
git fetch origin mejora/detalle-sla-paginacion
git switch --detach FETCH_HEAD
.venv/bin/python manage.py check --settings=config.settings_prueba
.venv/bin/python manage.py collectstatic --noinput --settings=config.settings_prueba
sudo cp -a /home/tamara/sstt-datos-prueba/static/. /var/www/sstt-prueba/static/
sudo systemctl start sstt-prueba
```

Abrir `https://sstt-pruebas.odts.win/sla-coordinadores/` con una cuenta administradora/supervisora y Ctrl+F5. Seleccionar un período con datos. Verificar al menos una ODT de cada caso: cumple 48 h, tardía LOG, tardía sin código, fecha inválida y sin coordinador. Comparar los porcentajes reales y ajustados por coordinador y por cuenta B2B/B2C. Mantener desactivada la sincronización automática de la Raspberry.

No copiar la base de pruebas a Windows. Este cambio no actualiza el servidor Windows.

## Formato de gráficos de columnas

Se mantienen las reglas y filtros. Los gráficos por coordinador y B2B/B2C muestran dos versiones: con justificaciones (ajustado) y sin ajuste (real). Cada gráfico conserva el formato de la referencia: columnas agrupadas Cumple (azul), No cumple (rojo), Total (verde), porcentaje en violeta y tabla de datos inferior, incluyendo TOTAL. Los gráficos son SVG locales, sin librerías externas ni consultas adicionales.

Total en el gráfico es el total evaluable: coincide con Cumple + No cumple. Las ODT con fechas inválidas siguen en Revisar en las tablas principales y fuera de los porcentajes. No se representan porcentajes sin denominador como cero: se muestra —. El total usa los conteos globales y su porcentaje ponderado existente. La escala se adapta al volumen, con base cero común por gráfico. Los nombres y valores se presentan como texto escapado; se ofrece tabla accesible para lectores de pantalla. En pantallas estrechas el gráfico puede desplazarse para conservar la lectura.

Validación de los gráficos: 864 pruebas correctas (6 nuevas de geometría, totales, SVG y página). Se revisó una renderización SVG con datos de muestra de la referencia, comprobando colores, alineación, etiquetas y total ponderado. No se incorporan dependencias nuevas al servidor ni se cambian las consultas de datos.

## Navegación del detalle de ODT

El detalle mantiene 50 ODT por página. Incluye los mismos enlaces numerados arriba y abajo, con página actual, anterior, siguiente y extremos. Conserva fechas, coordinador, tipo de cliente, justificación y selección múltiple de servicios; cada enlace vuelve al inicio del detalle. Cuenta y Tipo de cliente se presentan en columnas separadas. El contenedor tiene desplazamiento vertical y cabecera fija, sin limitar la altura de las otras tablas.

## Cumplimiento en terreno por coordinador

La sección de terreno es un subconjunto de las ODT ya filtradas. Incluye asignaciones o contratistas vinculados con etiqueta T. INTERNO, T. EXTERNO, INTERNO o EXTERNO, sin distinguir mayúsculas. No basta un nombre de coordinador, un campo vacío o una coincidencia dentro de otra palabra. Una ODT con ambas etiquetas se cuenta una vez. Se leen técnico y contratista en el mismo lote, sin consultas por fila.

La tabla y los dos gráficos usan únicamente los totales del subconjunto: primero con ajuste por justificaciones y después sin ajuste. Conservan 48 horas exactas, códigos LOG/CLI/REQ/COM y exclusión de fechas inválidas del denominador. Fechas, servicios, coordinador, tipo de cliente y filtro de marcas afectan también a terreno. Los indicadores y gráficos generales permanecen calculados sobre todas las ODT seleccionadas. Una sección vacía muestra cero ODT y porcentaje indefinido (—).
