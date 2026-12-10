"""Consultar el catálogo no concede permiso de modificación."""
from .acceso_coordinadores import es_coordinador_sstt


def puede_editar_cuentas(usuario):
    return (usuario.is_authenticated and usuario.is_active
            and usuario.has_perm("revisiones.administrar_cuentas_sstt")
            and not es_coordinador_sstt(usuario))


def puede_consultar_cuentas(usuario):
    return (usuario.is_authenticated and usuario.is_active
            and (puede_editar_cuentas(usuario) or es_coordinador_sstt(usuario)))
