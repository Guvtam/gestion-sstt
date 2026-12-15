"""Resumen financiero global: conserva la restricción de perfiles limitados."""
from .acceso_coordinadores import es_coordinador_sstt
from .acceso_instalacion import pagos_instalacion


def puede_ver_resumen_mensual(usuario):
    return (usuario.is_authenticated and usuario.is_active
            and usuario.has_perm("revisiones.ver_bandeja_sstt")
            and usuario.has_perm("revisiones.revisar_pago_sstt")
            and not es_coordinador_sstt(usuario) and not pagos_instalacion(usuario))
