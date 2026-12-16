"""Terreno exige una asignación identificada como técnico interno o externo."""
import re
from .servicios import normalizar_servicio

PATRON_TECNICO = re.compile(r"(?:^|[,;/])\s*(?:T\.?\s*)?(?:INTERNO|EXTERNO)(?=$|[\s\-:])")


def es_odt_terreno(tecnico, contratista):
    """Acepta la etiqueta en la asignación SoftGuard o su contratista vinculado."""
    return any(PATRON_TECNICO.search(normalizar_servicio(valor))
               for valor in (tecnico, contratista))
