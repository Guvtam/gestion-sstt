# Servicios únicos en Gestión de pagos

El desplegable de servicios reúne nombres originales y editados. Antes se comparaban literalmente, por lo que tildes, mayúsculas o espacios distintos generaban opciones repetidas.

Ahora se muestra una sola opción por nombre equivalente, conservando las etiquetas principales conocidas. Se ignoran diferencias de tildes en vocales, mayúsculas y espacios. No se unen palabras distintas ni categorías: Nueva instalación y Nueva instalación Cruzverde continúan separadas.

El filtrado de bandeja, opciones de contratistas, consulta AJAX, previsualización de facturación y PDF usa el mismo servicio efectivo: editado si existe, original en otro caso. Una edición vacía sigue siendo explícita. Los enlaces anteriores con variantes siguen funcionando y marcan la opción visible. No se reescriben las ODT ni los históricos; no hay migraciones ni cambios de permisos.

Esta rama parte de la mejora de selección múltiple del resumen mensual (PR118), que aún estaba pendiente de fusionar al prepararla, para conservar lo ya probado en Raspberry.

## Raspberry

Ejecutar una línea a la vez, deteniéndose si algún paso falla:

```bash
cd /home/tamara/gestion-sstt-prueba
sudo systemctl stop sstt-prueba
git restore -- ':(glob)**/__pycache__/*.pyc'
git fetch origin mejora/servicios-unicos-bandeja
git switch --detach FETCH_HEAD
.venv/bin/python manage.py check --settings=config.settings_prueba
sudo systemctl start sstt-prueba
```

Abrir Gestión de pagos en sstt-pruebas.odts.win y actualizar con Ctrl+F5. No requiere actualizar estáticos respecto de la rama PR118. Windows no se modifica.

Seleccionar Nueva instalación Cruzverde y comprobar que se incluyen sus variantes de nombre sin incorporar Nueva instalación. Comparar la selección con la previsualización de facturación y PDF. Las cantidades pueden aumentar respecto del filtro anterior cuando ahora incluye variantes equivalentes que antes quedaban fuera.
