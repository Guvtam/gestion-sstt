# Facturación complementaria de períodos anteriores

## Uso

En **Facturación → período ya terminado → contratista → Agregar complemento**, indica los números de ODT creadas o finalizadas después del período (máximo 100), el motivo y una nueva requisición. Previsualiza sus fechas reales, servicios efectivos y montos; después confirma. También se accede desde el detalle de una facturación original.

Ejemplo: la requisición 4830 del 21/10/2026 al 20/11/2026 conserva sus ODT y montos. Una ODT finalizada el 25/11/2026 por una diferencia se registra con otra requisición como complemento de esa facturación, dentro del período anterior. Su fecha de finalización no cambia. Puede haber varios complementos independientes de la misma original.

Requisitos: período terminado, facturación original existente con ODT, mismo contratista, ODT con creación o finalización posterior a ese período y una fecha de finalización registrada, aprobación efectiva según reglas vigentes, sin facturación previa y dentro del alcance del usuario. Una selección con alguna ODT inválida se rechaza completa. Una cabecera vacía o un complemento no pueden utilizarse como origen.

La vista previa firmada vincula usuario, origen, instantánea original, ODT, fechas de creación y finalización, servicios, montos, motivo y nueva requisición. Caduca a los 30 minutos (configurable con el plazo de confirmación existente). Cada confirmación vuelve a validar y guarda cabecera, items e historial de requisición en una sola transacción. El OneToOne de FacturacionODT sigue impidiendo facturar una ODT dos veces, incluso en su período de finalización o tras reenviar el formulario. Los montos facturados se congelan como en la facturación normal.

El historial y detalle identifican el origen, motivo, usuario y fecha de registro del complemento. La exportación por requisición incluye esa referencia y el informe de períodos indica tipo de registro y motivo. Los totales del historial incluyen el complemento una sola vez. La bandeja y sus filtros siguen utilizando las fechas reales de finalización: no se trasladan artificialmente ODT entre períodos.

Se conserva el permiso de exportación y su autorización operativa. Yasna mantiene exclusivamente Mantenimiento nueva instalación genérico, sin Cruzverde; la factura de origen debe estar completamente dentro de su alcance. No se modifican SoftGuard, fechas reales, facturas originales ni el flujo normal 21–20. Los períodos con complementos vinculados no pueden eliminarse desde la acción existente de eliminación de períodos, para preservar trazabilidad.

Una ODT creada el 03/12/2026 con finalización 20/11/2026 puede complementar el período 21/10–20/11 porque fue creada después del cierre. No se cambia ninguna fecha. El aviso de revisión de fechas de la bandeja permanece como información independiente. Si no tiene fecha de creación, se admite si su finalización es posterior. Si ambas fechas pertenecen al período original o son anteriores, se conserva el flujo normal de facturación. Una ODT sin fecha de finalización sigue bloqueada. Al actualizar esta corrección se debe volver a previsualizar (firma v2); no requiere una migración nueva.

## Probar primero en la Raspberry

Windows es producción (`sstt.odts.win`). La Raspberry es prueba (`sstt-pruebas.odts.win`), con su propia base. No copiar de vuelta esa base ni sus facturaciones de prueba a Windows.

Antes de cambiar de rama, inspeccionar `git status --short`; no descartar ajustes locales, configuración privada, bases o archivos subidos. Si hay cambios en los archivos de esta propuesta, resolverlos antes de continuar. No usar reset --hard, git clean ni git add indiscriminado.

```bash
cd /home/tamara/gestion-sstt-prueba
source .venv/bin/activate
git status --short
sudo systemctl stop sstt-prueba
```

Respaldar la base real configurada (SQLite backup, sin copiar en caliente el archivo):

```bash
python manage.py shell --settings=config.settings_prueba -c 'from pathlib import Path; from django.utils import timezone; from revisiones.management.commands.reparar_contratistas_odt import respaldar_sqlite; print(respaldar_sqlite(Path("/home/tamara/sstt-datos-prueba") / ("antes_complementos_" + timezone.now().strftime("%Y%m%d_%H%M%S") + ".sqlite3")))'
```

Descargar y probar la rama de este PR sin modificar main:

```bash
git fetch origin
git switch -c prueba-complementos --track origin/mejora/complementos-facturacion
```

Si esa rama local ya existe o cualquier comando falla, detenerse y revisar el mensaje; no forzar la operación. Aplicar la migración bajo el bloqueo común de sincronización:

```bash
python manage.py shell --settings=config.settings_prueba <<'PY'
from django.core.management import call_command
from revisiones.integraciones.bloqueo_sync import bloquear_sincronizacion
with bloquear_sincronizacion():
    call_command("migrate", interactive=False)
PY
python manage.py check --settings=config.settings_prueba
sudo systemctl start sstt-prueba
```

No hay nuevas dependencias ni archivos estáticos. Se reutilizan los estilos y marca existentes. Mantener deshabilitado el temporizador de sincronización de la Raspberry, como está configurado para pruebas. Si falla un paso, no continuar con la facturación; revisar el error antes de reiniciar o restaurar datos.

Prueba funcional: buscar una facturación de octubre–noviembre de un contratista; agregar una ODT posterior válida con una requisición distinta y motivo; verificar referencia original, fechas, montos y PDF; comprobar que la ODT ya no está disponible en la previsualización de facturación normal del período actual. Revisar también un caso rechazado y otro contratista: no deben guardarse.

## Paso posterior en Windows

Solo después de validar la Raspberry e integrar el PR. Respaldar la base configurada en Windows; deshabilitar temporalmente SSTT-Sincronizacion, esperar a que termine cualquier ejecución y detener SSTT-Web. Actualizar código, ejecutar migrate y check con `config.settings_windows_publico`, reactivar SSTT-Web y SSTT-Sincronizacion, verificar login, historial y próxima ejecución. No trasladar bases o ajustes de la Raspberry de pruebas.

La migración 0018 solo agrega columnas y conserva identificadores, montos, servicios e historial previos. Una vez registrados complementos, no revertir esa migración: se perderían sus referencias y motivos. Una restauración debe utilizar una copia consistente y conservar los registros posteriores.
