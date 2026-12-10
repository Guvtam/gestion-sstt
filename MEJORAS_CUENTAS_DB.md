# Cuentas: CECO DB, ubicación y consulta

## Comportamiento

- Si el nombre comienza con la palabra DB (DB-, DB - o db, entre otras variantes), se asigna 99-99-99 únicamente cuando el CECO está vacío o contiene solo espacios. DBNET y nombres con DB en medio no cumplen esta regla.
- Los CECO ya informados se conservan. No cambia la clasificación B2B/B2C ni la facturación.
- La migración 0019 completa las cuentas existentes. El guardado, la sincronización y las importaciones aplican la regla a nuevas cuentas. Las simulaciones no guardan datos.
- Al guardar se conservan filtros, página y el ancla de la cuenta. El navegador también recupera el desplazamiento vertical y horizontal. Si la cuenta deja de cumplir el filtro, desaparece del resultado; se conserva el filtro y la página disponible más cercana.
- Los coordinadores disponen de Consultar cuentas y CECO, con los mismos buscadores. No pueden guardar cambios, tampoco mediante peticiones directas.

La migración modifica únicamente CECO y la marca de revisión de CECO de las cuentas DB vacías. Su reversión no borra los CECO asignados: para volver exactamente al estado previo debe utilizarse el respaldo.

## Probar primero en Raspberry

No copiar la base de pruebas hacia Windows. La sincronización automática de la Raspberry debe seguir desactivada.

```bash
cd /home/tamara/gestion-sstt-prueba
source .venv/bin/activate
sudo systemctl stop sstt-prueba
python manage.py shell --settings=config.settings_prueba -c 'from pathlib import Path; from django.utils import timezone; from revisiones.management.commands.reparar_contratistas_odt import respaldar_sqlite; print(respaldar_sqlite(Path("/home/tamara/sstt-datos-prueba") / ("antes_cuentas_" + timezone.now().strftime("%Y%m%d_%H%M%S") + ".sqlite3")))'
git status --short
git fetch origin mejora/cuentas-db-consulta-contexto
git switch --detach FETCH_HEAD
python manage.py migrate --settings=config.settings_prueba
python manage.py check --settings=config.settings_prueba
python manage.py collectstatic --noinput --settings=config.settings_prueba
sudo cp -a /home/tamara/sstt-datos-prueba/static/. /var/www/sstt-prueba/static/
sudo systemctl start sstt-prueba
```

Si Git informa conflictos o modificaciones locales que impiden cambiar de versión, detenerse y conservar esos archivos. No usar reset ni borrar configuraciones.

Validar en sstt-pruebas.odts.win: una DB vacía recibe 99-99-99, una DB con CECO propio lo conserva; guardar en página 2 con filtro mantiene la ubicación; un coordinador consulta y busca sin ver controles de edición.

## Windows, después de validar y fusionar el PR

Deshabilitar SSTT-Sincronizacion y esperar que termine cualquier ejecución activa. Detener SSTT-Web y comprobar que terminó su proceso antes del respaldo. No reemplazar la base de producción con datos de la Raspberry.

```powershell
Set-Location C:\SSTT\gestion-sstt
.\.venv\Scripts\python.exe manage.py shell --settings=config.settings_windows_publico -c "from pathlib import Path; from django.utils import timezone; from revisiones.management.commands.reparar_contratistas_odt import respaldar_sqlite; print(respaldar_sqlite(Path('C:/SSTT/respaldo-raspberry') / ('antes_cuentas_' + timezone.now().strftime('%Y%m%d_%H%M%S') + '.sqlite3')))"
git status --short
git switch main
git pull --ff-only origin main
.\.venv\Scripts\python.exe manage.py migrate --settings=config.settings_windows_publico
.\.venv\Scripts\python.exe manage.py check --settings=config.settings_windows_publico
.\.venv\Scripts\python.exe manage.py collectstatic --noinput --settings=config.settings_windows_publico
Start-ScheduledTask -TaskName "SSTT-Web"
Enable-ScheduledTask -TaskName "SSTT-Sincronizacion"
```

Comprobar el puerto 8002 y abrir el sistema. No se requieren cambios en Cloudflare ni en los dominios.

## Validación del cambio

795 pruebas de Django y JavaScript correctas; sin migraciones de esquema pendientes. Las pruebas usan una base aislada y no modifican datos de los servidores.
