"""Asignación inicial: solo prefijo DB y CECO vacío; preservar el resto del catálogo."""
import re
from django.db import migrations


def completar_db(apps, schema_editor):
    Cuenta = apps.get_model("revisiones", "CatalogoCuenta")
    consulta = Cuenta.objects.using(schema_editor.connection.alias)
    for cuenta in consulta.only("pk", "nombre_cuenta", "ceco").iterator(chunk_size=500):
        if (not str(cuenta.ceco or "").strip()
                and re.match(r"^DB(?=$|[\s\-–—:])", str(cuenta.nombre_cuenta or "").strip(), re.IGNORECASE)):
            consulta.filter(pk=cuenta.pk, ceco=cuenta.ceco).update(ceco="99-99-99", requiere_revision_ceco=False)


class Migration(migrations.Migration):
    dependencies = [("revisiones", "0018_complemento_facturacion")]
    operations = [migrations.RunPython(completar_db, migrations.RunPython.noop)]
