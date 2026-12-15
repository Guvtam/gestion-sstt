"""Opciones del Excel, aplicadas a la cuenta de la ODT sin modificar su catálogo."""
from ..dominio.servicios import categoria_servicio

CLIENTES_RESUMEN = (
    ("", "Todas"), ("COCA_COLA", "Coca Cola"), ("CRUZ_VERDE", "Cruz Verde"),
    ("SAAM", "SAAM"), ("ABASTIBLE", "Abastible"), ("TATTERSALL", "Tattersall"),
    ("B2B", "B2B"), ("B2C", "B2C"), ("PREVENTIVOS", "Preventivos"), ("RENOVACION", "Renovación"),
)
PATRONES_CLIENTE = {
    "COCA_COLA": r"\bCOCA[\s\-]*COLA\b", "CRUZ_VERDE": r"\bCRUZ[\s\-]*VERDE\b",
    "SAAM": r"\bSAAM\b", "ABASTIBLE": r"\bABASTIBLE\b", "TATTERSALL": r"\bTATTERSALL?\b",
}


def filtrar_cliente(qs, cliente, *, historico=False):
    if cliente not in dict(CLIENTES_RESUMEN):
        raise ValueError("Cliente no válido.")
    prefijo = "odt__" if historico else ""
    if cliente in ("B2B", "B2C"):
        return qs.filter(**{prefijo + "tipo_cliente": cliente})
    if cliente in PATRONES_CLIENTE:
        return qs.filter(**{prefijo + "cuenta_completa__iregex": PATRONES_CLIENTE[cliente]})
    return qs


def coincide_servicio_cliente(servicio, cliente):
    categoria = {"PREVENTIVOS": "preventivo", "RENOVACION": "renovacion"}.get(cliente)
    return categoria is None or categoria_servicio(servicio) == categoria
