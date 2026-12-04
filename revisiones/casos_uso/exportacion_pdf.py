"""Composición de reportes a partir de filas autorizadas por el adaptador HTTP."""
from io import BytesIO
import zipfile
from ..cuentas_utils import cargar_catalogo_cuentas
from ..servicios_sql import consultar_historial_odt
from ..pdf.documento_contratista import construir_documento_contratista
from ..pdf.componentes import nombre_archivo_seguro


def generar_pdf_contratista(nombre_contratista, registros_contratista, desde, hasta,
                            requisicion="", historico=False, datos_contratista=None,
                            incluir_bancarios=False, complemento=None):
    filas = list(registros_contratista)
    catalogo = cargar_catalogo_cuentas(o.cuenta_completa for o, _, _, _ in filas)
    # La falta de historial por fallo del origen no se convierte en historial vacío.
    historiales = {}
    for odt, _, _, _ in filas:
        if odt.numero not in historiales:
            historiales[odt.numero] = consultar_historial_odt(odt.numero)
    return construir_documento_contratista(
        nombre_contratista, filas, desde, hasta, requisicion=requisicion,
        historico=historico, datos_contratista=datos_contratista,
        incluir_bancarios=incluir_bancarios, catalogo_clientes=catalogo, historiales=historiales, complemento=complemento,
    )


def generar_zip_facturacion(grupos, requisiciones, desde, hasta, *,
                            incluir_bancarios, generar_pdf, resolver_contratista, nombres=None, complementos=None):
    archivo = BytesIO()
    # Solo se devuelven bytes si todos los documentos terminaron correctamente.
    with zipfile.ZipFile(archivo, mode="w", compression=zipfile.ZIP_DEFLATED) as salida:
        for indice, (clave, filas) in enumerate(grupos.items(), start=1):
            nombre = nombres[clave] if nombres is not None else clave
            contenido = generar_pdf(
                nombre_contratista=nombre, registros_contratista=filas,
                desde=desde, hasta=hasta, requisicion=requisiciones.get(clave, ""),
                historico=True, datos_contratista=resolver_contratista(nombre),
                incluir_bancarios=incluir_bancarios,
                **({"complemento": complementos[clave]} if complementos and clave in complementos else {}),
            )
            seguro = nombre_archivo_seguro(nombre)
            if nombres is not None:
                req = nombre_archivo_seguro(requisiciones.get(clave) or 'Pendiente')[:40]
                seguro = f"{seguro}_Req_{req}_F{nombre_archivo_seguro(clave)}"
            salida.writestr(f"{indice:02d}_{seguro}_{desde:%Y%m%d}_{hasta:%Y%m%d}.pdf", contenido)
    return archivo.getvalue()
